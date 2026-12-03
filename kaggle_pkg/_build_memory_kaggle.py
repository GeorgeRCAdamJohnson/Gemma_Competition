"""Freeze the isolated memory/control arms in a private four-L4 Kaggle notebook."""
import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile

from colab_fasteval._build_memory_arm import hashes
from kaggle_pkg.memory_runner import (
    SMOKE_SECONDS, TASK_LIMITS, WIRING_PROMPT, WIRING_TASK_ID, wiring_task,
)


ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "kaggle_pkg" / "push_memory_v8"
ARMS = ROOT / "colab_fasteval" / "arms_memory_kaggle_v8"
TASK_BUNDLE = ROOT / "colab_fasteval" / "_context_history_inputs.tar"
SLUG = "comfyops/e4b-task-memory-20261114"


def cell(source, number):
    ast.parse(source)
    return {"cell_type": "code", "id": f"memory-{number}", "metadata": {},
            "source": source.splitlines(keepends=True), "outputs": [], "execution_count": None}


def build():
    if DEST.exists():
        raise FileExistsError(f"Refusing to overwrite {DEST}")
    manifest = json.loads((ARMS / "build.json").read_text())
    assert hashes(ARMS / "N_none") == manifest["baseline_files"]
    assert hashes(ARMS / "M_memory") == manifest["memory_files"]
    task_raw = TASK_BUNDLE.read_bytes()
    assert hashlib.sha256(task_raw).hexdigest() == "11ec9f239673891871afff1a98f0a62a7f3a3038e70e31dad21a8945e2202f25"
    with tarfile.open(fileobj=io.BytesIO(task_raw)) as archive:
        tasks = archive.extractfile("tasks.jsonl").read()
        ids_raw = archive.extractfile("ab_tasks.json").read()
    ids = json.loads(ids_raw)
    assert len(ids) == len(set(ids)) == 26 and "fastapi_14492" in ids
    files = {"tasks.jsonl": tasks, "ab_tasks.json": ids_raw}
    template_task = next(json.loads(line) for line in tasks.splitlines()
                         if json.loads(line)["instance_id"] == WIRING_TASK_ID)
    wiring_tasks = (json.dumps(wiring_task(template_task)) + "\n").encode()
    files["wiring_tasks.jsonl"] = wiring_tasks
    for arm in ("N_none", "M_memory"):
        for name in hashes(ARMS / arm):
            files[f"arms/{arm}/{name}"] = (ARMS / arm / name).read_bytes()
    wiring_files = {}
    for name in hashes(ARMS / "M_memory"):
        data = (WIRING_PROMPT.encode() if name == "sub_agents/prompts/fixer.md"
                else (ARMS / "M_memory" / name).read_bytes())
        files[f"wiring_arm/{name}"] = data
        wiring_files[name] = hashlib.sha256(data).hexdigest()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    bundle = stream.getvalue()
    bundle_sha = hashlib.sha256(bundle).hexdigest()
    template_dir = ROOT / "kaggle_pkg" / "push_e4b_cap_ab"
    template = json.loads((template_dir / "e4b-cap-ab.ipynb").read_text())
    guard = """
import subprocess
hardware = subprocess.run(
    ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
    capture_output=True, text=True, check=True,
).stdout.strip().splitlines()
print("ALLOCATED_GPUS", hardware, flush=True)
assert len(hardware) == 4 and all("L4" in name for name in hardware), hardware
"""
    stage = """
import base64, hashlib, io, json, os, sys, tarfile
from pathlib import Path
import torch
from adk_submission import compile_submission, ModelRegistry
WORK = Path("/kaggle/working")
bundle = base64.b64decode("__BUNDLE__")
assert hashlib.sha256(bundle).hexdigest() == "__SHA__"
with tarfile.open(fileobj=io.BytesIO(bundle)) as archive:
    archive.extractall(WORK, filter="data")
TASKS = WORK / "tasks.jsonl"
TASK_IDS = json.loads((WORK / "ab_tasks.json").read_text())
assert len(TASK_IDS) == len(set(TASK_IDS)) == 26
assert {json.loads(line)["instance_id"] for line in TASKS.read_text().splitlines()} == set(TASK_IDS)
AGENT_DIRS = {arm: WORK / "arms" / arm for arm in ("N_none", "M_memory")}
WIRING_AGENT = WORK / "wiring_arm"
WIRING_TASKS = WORK / "wiring_tasks.jsonl"
AGENT = AGENT_DIRS["M_memory"]
SNAPS = None
for candidate in Path("/kaggle/input").rglob(TASK_IDS[0] + ".tgz"):
    if all((candidate.parent / (task + ".tgz")).is_file() for task in TASK_IDS):
        SNAPS = candidate.parent
        break
if SNAPS is None:
    archives = sorted(Path("/kaggle/input").rglob("snapshots.tar"))
    assert len(archives) == 1, ("Snapshots missing or ambiguous", archives)
    SNAPS = Path("/tmp/memory_snaps")
    SNAPS.mkdir()
    with tarfile.open(archives[0]) as archive:
        archive.extractall(SNAPS, filter="data")
assert all((SNAPS / (task + ".tgz")).is_file() for task in TASK_IDS)
# Structural compiler check only; actual sandbox/tool bindings are checked by the smoke eval.
def tool_stub(name):
    def function():
        raise RuntimeError("Compile-only placeholder must never execute")
    function.__name__ = name
    return function
tool_names = ("run_command", "read_file", "edit_file", "write_file", "get_status",
              "get_code_neighbors", "search_similar_code", "get_code_subgraph", "submit_patch")
models = ModelRegistry()
models.register("gemma-4-e4b-it-qat-w4a16-ct", "gemma-4-e4b-it-qat-w4a16-ct")
for arm, path in {**AGENT_DIRS, "synthetic_wiring": WIRING_AGENT}.items():
    compile_submission(path, {name: tool_stub(name) for name in tool_names}, models)
    print("STRUCTURAL_COMPILE_OK", arm, flush=True)
print("REGISTERED_INPUTS_OK", len(TASK_IDS), "__SHA__", flush=True)
""".replace("__BUNDLE__", base64.b64encode(bundle).decode()).replace("__SHA__", bundle_sha)
    boot = "".join(template["cells"][3]["source"])
    assert "startup_timeout=60*25" in boot and "range(1,4)" in boot
    boot = boot.replace("startup_timeout=60*25", "startup_timeout=480").replace("range(1,4)", "range(1,2)")
    runner = (ROOT / "kaggle_pkg" / "memory_runner.py").read_text()
    runner += ("\nrun_experiment(WORK, AGENT_DIRS, TASKS, TASK_IDS, SNAPS, BASE_URLS, SERVERS,"
               " wiring_agent=WIRING_AGENT, wiring_tasks=WIRING_TASKS)\n")
    notebook = {
        "nbformat": 4, "nbformat_minor": 5, "metadata": template["metadata"],
        "cells": [
            {"cell_type": "markdown", "id": "memory-intro", "metadata": {}, "source": [
                "# E4B v8: lean protocol (no per-task pytest), full 104/arm\n",
                "Private diagnostic, no LoRA or leaderboard submission. Fixture is NOT a benchmark score or main-policy test.\n",
                "The per-task focused pytest check is removed from BOTH arms to restore throughput; the\n",
                "verifier gate still runs the regression check. Memory channel (recall/note/show) retained.\n",
                "One round/GPU; order alternates. ~47-minute eval deadline; 60-minute notebook cap.\n",
            ]},
            cell(guard, 1), cell("".join(template["cells"][1]["source"]), 2),
            cell(stage, 3), cell(boot, 4), cell(runner, 5),
        ],
    }
    metadata = json.loads((template_dir / "kernel-metadata.json").read_text())
    metadata.pop("id_no", None)
    metadata.update(id=SLUG, title="E4B task memory 20261114", code_file="memory.ipynb")
    DEST.mkdir()
    (DEST / "memory.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    (DEST / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    registration = {
        "slug": SLUG, "bundle_sha256": bundle_sha,
        "notebook_sha256": hashlib.sha256((DEST / "memory.ipynb").read_bytes()).hexdigest(),
        "tasks_sha256": hashlib.sha256(tasks).hexdigest(), "task_ids": ids,
        "arm_hashes": {arm: hashlib.sha256(json.dumps(hashes(ARMS / arm), sort_keys=True).encode()).hexdigest()
                       for arm in ("N_none", "M_memory")},
        "rounds": 4, "concurrency_per_gpu": 8, "eval_seconds": 2850, "notebook_seconds": 3600,
        "protocol_revision": 6,
        "experiment_revision": 8,
        "comparison": "same prompts/tools/gate; saved evidence present vs withheld",
        "criteria": {"round_wins_at_least": 3, "extra_solves_at_least": 4,
                     "first_recall_delivery_each_arm_at_least": 99,
                     "control_nonempty_recalls": 0},
        "task_limits": TASK_LIMITS,
        "smoke": {
            "kind": "synthetic_wiring_fixture", "task_ids": [WIRING_TASK_ID], "concurrency": 1,
            "process_timeout_seconds": SMOKE_SECONDS, "task_limits": TASK_LIMITS,
            "tasks_sha256": hashlib.sha256(wiring_tasks).hexdigest(),
            "agent_hash": hashlib.sha256(json.dumps(wiring_files, sort_keys=True).encode()).hexdigest(),
            "required": ["complete", "fixture_resolved", "first_recall_payload",
                         "edit_check_note_gate_submit_in_order"],
            "warning": "Borrowed snapshot identity only; separate prompt/oracle; excluded from all main scores.",
        },
    }
    (DEST / "registration.json").write_text(json.dumps(registration, indent=2), encoding="utf-8")
    return registration


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
