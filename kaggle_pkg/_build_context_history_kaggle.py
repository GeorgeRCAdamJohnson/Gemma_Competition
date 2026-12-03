"""Build a separate five-pair context-history replication on four Kaggle L4s."""

import base64
import hashlib
import io
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "kaggle_pkg" / "push_context_history"
BUNDLE = ROOT / "colab_fasteval" / "_context_history_inputs.tar"
SHA = "11ec9f239673891871afff1a98f0a62a7f3a3038e70e31dad21a8945e2202f25"
raw = BUNDLE.read_bytes()
assert hashlib.sha256(raw).hexdigest() == SHA
with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
    tasks = json.load(archive.extractfile("ab_tasks.json"))
assert len(tasks) == len(set(tasks)) == 26
source = ROOT / "kaggle_pkg" / "push_e4b_cap_ab"
template = json.loads((source / "e4b-cap-ab.ipynb").read_text(encoding="utf-8"))

guard = '''
import subprocess
hardware = subprocess.run(
    ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
    capture_output=True, text=True, check=True,
).stdout.strip().splitlines()
print("ALLOCATED_GPUS", hardware, flush=True)
assert len(hardware) == 4 and all("L4" in name for name in hardware), hardware
'''
stage = '''
import base64, hashlib, io, json, os, sys, tarfile
from pathlib import Path
import torch
assert torch.cuda.device_count() == 4, "Need exactly four GPUs"
WORK = Path("/kaggle/working")
bundle = base64.b64decode("__BUNDLE__")
assert hashlib.sha256(bundle).hexdigest() == "__SHA__"
with tarfile.open(fileobj=io.BytesIO(bundle)) as archive:
    archive.extractall(WORK, filter="data")
TASKS = WORK / "tasks.jsonl"
assert hashlib.sha256(TASKS.read_bytes()).hexdigest() == "553ff06b23d2c38522727fd40a73f31e1037acbb209b3b35d8c093f4981bda94"
TASK_IDS = json.loads((WORK / "ab_tasks.json").read_text())
assert len(TASK_IDS) == len(set(TASK_IDS)) == 26
assert {json.loads(line)["instance_id"] for line in TASKS.read_text().splitlines() if line.strip()} == set(TASK_IDS)
AGENT_DIRS = {name: WORK / "arms" / name for name in ("H_default", "N_none")}
for name, expected in (("H_default", "b2ee20700b80"), ("N_none", "84f904c63afd")):
    files = {path.relative_to(AGENT_DIRS[name]).as_posix(): path.read_bytes()
             for path in AGENT_DIRS[name].rglob("*") if path.is_file()}
    actual = hashlib.sha1(b"".join(files[key] for key in sorted(files))).hexdigest()[:12]
    assert actual == expected, (name, actual)
AGENT = AGENT_DIRS["H_default"]
SNAPS = None
for candidate in Path("/kaggle/input").rglob(TASK_IDS[0] + ".tgz"):
    if all((candidate.parent / (task + ".tgz")).is_file() for task in TASK_IDS):
        SNAPS = candidate.parent
        break
if SNAPS is None:
    archives = sorted(Path("/kaggle/input").rglob("snapshots.tar"))
    assert len(archives) == 1, ("Snapshots missing or ambiguous", archives)
    SNAPS = Path("/tmp/context_snaps")
    SNAPS.mkdir()
    with tarfile.open(archives[0]) as archive:
        archive.extractall(SNAPS, filter="data")
assert all((SNAPS / (task + ".tgz")).is_file() for task in TASK_IDS), SNAPS
print("REGISTERED_INPUTS_OK", len(TASK_IDS), "tasks", "snapshots", SNAPS, flush=True)
'''.replace("__BUNDLE__", base64.b64encode(raw).decode()).replace("__SHA__", SHA)

evaluate = '''
import concurrent.futures
import json
import os
import subprocess
import threading
import time
import yaml

assert len(BASE_URLS) == 4, "Need four ready model servers"
OUT = Path("/kaggle/working/context_results")
OUT.mkdir(exist_ok=False)
PROGRESS = Path("/kaggle/working/context_progress.json")
DEADLINE = time.monotonic() + 90 * 60
PASSES = []
LOCK = threading.Lock()
SCHEDULE = {0: [1, 5], 1: [2], 2: [3], 3: [4]}
print("ROUND_SCHEDULE", SCHEDULE, "concurrency=8/GPU", flush=True)

def caps(agent):
    raw = yaml.safe_load((agent / "eval_config.yaml").read_text())
    config = raw.get("evaluation", raw)
    result = []
    for key, flag in (("max_tool_calls", "--max-tool-calls"),
                      ("max_time_minutes", "--max-time-minutes"), ("max_turns", "--max-turns")):
        if config.get(key) is not None:
            result += [flag, str(config[key])]
    return result

def node(gpu):
    for rnd in SCHEDULE[gpu]:
        order = ["H_default", "N_none"] if rnd % 2 else ["N_none", "H_default"]
        for arm in order:
            remaining = DEADLINE - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Evaluation deadline reached before round " + str(rnd))
            out = OUT / arm / ("round_" + str(rnd))
            out.mkdir(parents=True, exist_ok=False)
            agent = AGENT_DIRS[arm]
            command = [sys.executable, "-m", "swegemma", "eval",
                       "--tasks", str(TASKS), "--snapshots-dir", str(SNAPS),
                       "--results-dir", str(out), "--submission-dir", str(agent),
                       "--sandbox", "subprocess", "--concurrency", "8", "--display", "quiet"] + caps(agent)
            for task in TASK_IDS:
                command += ["--task-id", task]
            env = dict(os.environ, OPENAI_BASE_URL=BASE_URLS[gpu], OPENAI_API_KEY="EMPTY")
            print("PASS_START", gpu, rnd, arm, flush=True)
            start = time.monotonic()
            timed_out = False
            with (out / "eval_stdout.txt").open("w") as stdout, (out / "eval_stderr.txt").open("w") as stderr:
                try:
                    process = subprocess.run(command, env=env, stdout=stdout, stderr=stderr,
                                             timeout=min(3600, remaining))
                    rc = process.returncode
                except subprocess.TimeoutExpired:
                    rc = 124
                    timed_out = True
            result = out / "task_results.jsonl"
            rows = [json.loads(line) for line in result.read_text().splitlines() if line.strip()] if result.exists() else []
            compact = [{"id": row["instance_id"], "resolved": bool(row.get("resolved")),
                        "calls": row.get("tool_calls"), "llm": row.get("total_llm_calls"),
                        "patch": row.get("agent_patch_size"), "dur": row.get("duration_seconds"),
                        "err": str(row.get("error") or "")} for row in rows]
            complete = rc == 0 and len(rows) == 26 and {row["id"] for row in compact} == set(TASK_IDS)
            record = {"node": gpu, "round": rnd, "arm": arm, "rc": rc, "complete": complete,
                      "timed_out": timed_out, "seconds": round(time.monotonic() - start),
                      "n": len(rows), "solved": sum(row["resolved"] for row in compact), "rows": compact}
            with LOCK:
                PASSES.append(record)
                pending = PROGRESS.with_suffix(".tmp")
                pending.write_text(json.dumps({"cohort": "kaggle_context_20261114", "passes": PASSES}))
                pending.replace(PROGRESS)
            print("PASS_END", {key: value for key, value in record.items() if key != "rows"}, flush=True)
            if not complete:
                raise RuntimeError("Incomplete pass; preserved raw outputs at " + str(out))

try:
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(node, gpu) for gpu in range(4)]
        for future in concurrent.futures.as_completed(futures):
            future.result()
    assert {(p["round"], p["arm"]) for p in PASSES} == {
        (rnd, arm) for rnd in range(1, 6) for arm in AGENT_DIRS
    } and all(p["complete"] for p in PASSES)
    print("ALL_5_PAIRED_ROUNDS_COMPLETE", flush=True)
finally:
    for server in SERVERS:
        server.stop()
'''

def code(text):
    compile(text, "<generated Kaggle cell>", "exec")
    return {"cell_type": "code", "metadata": {}, "source": text.splitlines(keepends=True),
            "outputs": [], "execution_count": None}

notebook = {
    "nbformat": 4, "nbformat_minor": 5, "metadata": template["metadata"],
    "cells": [
        {"cell_type": "markdown", "metadata": {}, "source": [
            "# Separate E4B context-history replication: five paired rounds, four L4 GPUs\n",
            "GPU0 runs rounds 1 and 5; GPUs 1-3 run rounds 2-4. Both arms share each round's GPU.\n",
            "Results are separate from Colab. Preserve all raw outputs; no leaderboard submission.\n",
        ]},
        code(guard), code("".join(template["cells"][1]["source"])),
        code(stage), code("".join(template["cells"][3]["source"])), code(evaluate),
    ],
}
metadata = json.loads((source / "kernel-metadata.json").read_text(encoding="utf-8"))
metadata.pop("id_no", None)
metadata.update(id="comfyops/e4b-context-history-20261114",
                title="E4B context history 20261114", code_file="context-history.ipynb")
DEST.mkdir(exist_ok=True)
(DEST / "context-history.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
(DEST / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print("BUILT", DEST, "5 paired rounds, 4 L4s required, original bundle verified")
