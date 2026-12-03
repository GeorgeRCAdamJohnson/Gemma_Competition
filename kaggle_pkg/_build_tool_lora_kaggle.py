"""Build frozen full129, control or overflow-recovery E4B p5 notebooks."""
import argparse
import ast
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile

from kaggle_pkg.tool_lora_runner import (
    CONCURRENCY, EVIDENCE_ADAPTER, EVIDENCE_EVAL_SECONDS, EVIDENCE_NOTEBOOK_SECONDS,
    REPEAT_NOTEBOOK_SECONDS, REPEAT_ROUNDS, REPEAT_SECONDS, REPEAT_SEED,
)


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "kaggle_pkg" / "push_tool_lora_p5_v2"
BASELINE = ROOT / "colab_fasteval" / "arms_gate_fix" / "G_startup"
MODEL = "gemma-4-e4b-it-qat-w4a16-ct"
ADAPTER = "tool_state_p5"
ADAPTER_SHA = "9aa8cbb60795b137f061c4f887f50b2f1118c975d9ef41b1e083c209379b4a92"
CONTROL_IDS = ["rich_3006", "rich_3454", "rich_3905"]
SEED_DATASET = "comfyops/e4b-evidence-to-edit-seed-pilot"
SEED_SLUG = "comfyops/e4b-evidence-to-edit-seed39"
TASK_DATASET = "comfyops/gemma129-taskdefs"


def digest(value):
    return hashlib.sha256(value).hexdigest()


def cell(source, number):
    ast.parse(source)
    return {"cell_type": "code", "id": f"lora-{number}", "metadata": {},
            "source": source.splitlines(keepends=True), "outputs": [], "execution_count": None}


def build(*, controls=False, overflow_recovery=False, recovery_context=65536, repeat_benchmark=False,
          seed_run=None):
    evidence_seed = seed_run is not None
    score39 = repeat_benchmark or evidence_seed
    if sum((controls, overflow_recovery, repeat_benchmark, evidence_seed)) > 1:
        raise ValueError("Select only one follow-up mode")
    if recovery_context not in (65536, 131072) or (not overflow_recovery and recovery_context != 65536):
        raise ValueError("Select65536 or131072 tokens only for overflow recovery")
    context_tag = "64k" if recovery_context == 65536 else "131k"
    destination = (ROOT / "kaggle_pkg" / f"push_tool_lora_p5_overflow{context_tag}" if overflow_recovery else
                   ROOT / "kaggle_pkg" / "push_tool_lora_p5_repeat39" if repeat_benchmark else
                   ROOT / "kaggle_pkg" / "push_e4b_evidence_seed39" if evidence_seed else
                   ROOT / "kaggle_pkg" / "push_tool_lora_p5_controls_v2" if controls else DEST)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    files = {"tasks.jsonl": (ROOT / "tasks.jsonl").read_bytes()}
    tasks = [json.loads(line) for line in files["tasks.jsonl"].splitlines() if line.strip()]
    evidence = None
    if score39:
        manifest = ROOT / "Outputs" / "_solvable85.json"
        progress = ROOT / "Outputs" / "e4b_repro_ab" / "variance_ab.json"
        manifest_bytes = manifest.read_bytes()
        progress_bytes = progress.read_bytes()
        selected = set(json.loads(manifest_bytes)["ever"])
        historical = [run for run in json.loads(progress_bytes)["passes"]
                      if run["arm"] == "ARM_F_retry_fresh"]
        if (len(selected) != 39 or len(historical) != 16
                or any(not run["complete"] or len(run["rows"]) != 39
                       or {row["id"] for row in run["rows"]} != selected for run in historical)):
            raise ValueError("The historic manifest and all 16 fresh-retry passes must agree on the 39 IDs")
        previous = json.loads((ROOT / "Outputs" / "kaggle_tool_lora_p5_129_v2" /
                               "package" / "registration.json").read_bytes())
        if digest(files["tasks.jsonl"]) != previous["tasks_sha256"]:
            raise ValueError("Original full129 task definitions changed")
        tasks = [task for task in tasks if task["instance_id"] in selected]
        files["tasks.jsonl"] = b"".join((json.dumps(task) + "\n").encode() for task in tasks)
        evidence = {"manifest_sha256": digest(manifest_bytes),
                    "historical_progress_sha256": digest(progress_bytes),
                    "historical_fresh_retry_resolves_by_pass": [run["k"] for run in historical],
                    "historical_comparison": "Fresh retry is historical context, not the live G_startup base arm"}
    adapter_name = EVIDENCE_ADAPTER if evidence_seed else ADAPTER
    adapter_dataset = SEED_DATASET if evidence_seed else "comfyops/e4b-tool-state-lora-p5"
    adapter_sha = ADAPTER_SHA
    seed_weights = None
    seed_upload = ROOT / "kaggle_pkg" / "upload_e4b_evidence_seed"
    if seed_run is not None:
        if seed_upload.exists():
            raise FileExistsError(f"Refusing to overwrite {seed_upload}")
        outcome = json.loads((seed_run / "outcome.json").read_bytes())
        adapter_dir = seed_run / "training" / "adapter"
        seed_weights = adapter_dir / "adapter_model.safetensors"
        adapter_sha = digest(seed_weights.read_bytes())
        config_sha = digest((adapter_dir / "adapter_config.json").read_bytes())
        if (outcome["status"] != "pilot_trained_requires_serving_probe" or outcome["steps"] != 3
                or adapter_sha != outcome["adapter_sha256"]
                or config_sha != outcome["adapter_config_sha256"]):
            raise ValueError("Require the intact mapped adapter from the completed three-update pilot")
        repeat = json.loads((ROOT / "Outputs" / "kaggle_tool_lora_p5_repeat39" /
                             "package" / "registration.json").read_bytes())
        if digest(files["tasks.jsonl"]) != repeat["tasks_sha256"]:
            raise ValueError("Task definitions differ from frozen repeat39")
    else:
        config_sha = digest((ROOT / "kaggle_pkg" / "upload_e4b_tool_lora_p5" / "adapter_config.json").read_bytes())
    if overflow_recovery:
        source = ROOT / "Outputs" / "kaggle_tool_lora_p5_129_v2" / "results" / "lora_progress.json"
        previous = json.loads((source.parents[1] / "package" / "registration.json").read_text())
        if digest(files["tasks.jsonl"]) != previous["tasks_sha256"]:
            raise ValueError("Original full129 task definitions changed")
        progress = json.loads(source.read_text())["tasks"]
        if (len(progress) != 129 or len({row["id"] for row in progress}) != 129
                or {row["id"] for row in progress} != {task["instance_id"] for task in tasks}):
            raise ValueError("Require the complete original full129 progress")
        selected = {row["id"] for row in progress
                    if "ContextWindowExceededError" in str((row.get("result") or {}).get("error"))}
        if len(selected) != 22:
            raise ValueError(f"Registered overflow cohort must have22 tasks, found{len(selected)}")
        evidence = {"source": str(source.relative_to(ROOT)), "sha256": digest(source.read_bytes()),
                    "selection": "All22 recorded p5 context overflows; original task-file order",
                    "original_tasks_sha256": digest(files["tasks.jsonl"]),
                    "prior_slug": "comfyops/e4b-tool-lora-p5-129", "prior_version": 2,
                    "prior_notebook_sha256": previous["notebook_sha256"]}
        tasks = [task for task in tasks if task["instance_id"] in selected]
        files["tasks.jsonl"] = b"".join((json.dumps(task) + "\n").encode() for task in tasks)
    if controls:
        source = ROOT / "Outputs" / "e4b_repro_ab" / "variance_ab.json"
        history = json.loads(source.read_text())
        evidence = {"source": str(source.relative_to(ROOT)), "sha256": digest(source.read_bytes()),
                    "selection": "Existing solvable cohort; retain its three16/16 E4B controls",
                    "historical_policy": "ARM_F_retry_fresh, not identical to G_startup",
                    "tasks": {}}
        for task in CONTROL_IDS:
            rows = [row for run in history["passes"] if run["arm"] == "ARM_F_retry_fresh"
                    for row in run["rows"] if row["id"] == task]
            if len(rows) != 16 or not all(row["resolved"] is True and not row["err"] for row in rows):
                raise ValueError(f"Positive control no longer matches registered evidence: {task}")
            raw = ROOT / "Outputs" / "e4b_repro_ab" / "results" / "node0" / "run_1" / "task_results.jsonl"
            grade = next(row for row in map(json.loads, raw.read_text().splitlines())
                         if row["instance_id"] == task)
            if grade["resolved"] is not True or grade["test_exit_code"] != 0 or grade["error"]:
                raise ValueError(f"Raw positive-control test grade failed: {task}")
            evidence["tasks"][task] = {"resolved": 16, "attempts": 16, "raw_grade": grade,
                                      "raw_grade_source": str(raw.relative_to(ROOT)),
                                      "raw_grade_source_sha256": digest(raw.read_bytes())}
        tasks = [next(row for row in tasks if row["instance_id"] == task) for task in CONTROL_IDS]
        files["tasks.jsonl"] = b"".join((json.dumps(task) + "\n").encode() for task in tasks)
    ids = [task["instance_id"] for task in tasks]
    count = 39 if score39 else 22 if overflow_recovery else 3 if controls else 129
    if len(ids) != len(set(ids)) or len(ids) != count or any(not task["test_patch"] for task in tasks):
        raise ValueError(f"Require {count} unique tasks with their grading patches")
    files["ab_tasks.json"] = json.dumps(ids).encode()
    baseline_hashes = {}
    arm_hashes = {}
    for source in sorted(BASELINE.rglob("*")):
        if not source.is_file():
            continue
        name = source.relative_to(BASELINE).as_posix()
        data = source.read_bytes()
        baseline_hashes[name] = digest(data)
        if controls or repeat_benchmark:
            files[f"arms/G_startup_base/{name}"] = data
        if name == "sub_agents/fixer.yaml":
            old = f"model: {MODEL}\n".encode()
            if data.count(old) != 1:
                raise ValueError("Expected one fixer model declaration")
            data = data.replace(old, old + f"adapter: {adapter_name}\n".encode(), 1)
        files[f"arms/G_startup_lora/{name}"] = data
        arm_hashes[name] = digest(data)
    if (overflow_recovery or score39) and (
            baseline_hashes != previous["baseline_file_hashes"]
            or (not evidence_seed and (arm_hashes != previous["treatment_file_hashes"]
                                       or adapter_sha != previous["adapter_sha256"]))):
        raise ValueError("Follow-up must preserve the original baseline and, for p5, its treatment")
    task_sha = digest(files["tasks.jsonl"])
    if evidence_seed:
        del files["tasks.jsonl"]
    for name in ("memory_runner.py", "memory_isolated_runner.py", "tool_lora_runner.py"):
        files[f"support/kaggle_pkg/{name}"] = (ROOT / "kaggle_pkg" / name).read_bytes()
    files["support/kaggle_pkg/__init__.py"] = b""
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in sorted(files.items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    bundle = gzip.compress(stream.getvalue(), mtime=0)
    guard = """
import os, subprocess
from pathlib import Path
os.environ.update(LITELLM_LOCAL_MODEL_COST_MAP="True", LITELLM_TELEMETRY="False",
                  VLLM_WORKER_MULTIPROC_METHOD="spawn", TRANSFORMERS_NO_TF="1",
                  VLLM_NO_USAGE_STATS="1", OTEL_SDK_DISABLED="true")
hardware = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                          capture_output=True, text=True, check=True).stdout.strip().splitlines()
print("ALLOCATED_GPUS", hardware, flush=True)
if len(hardware) != 4 or any("L4" not in name for name in hardware):
    raise RuntimeError(f"Registration requires exactly four L4s: {hardware}")
"""
    stage = """
import base64, hashlib, io, json, shutil, sys, tarfile
from pathlib import Path
from adk_submission import discover_adapters
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
from transformers import AutoTokenizer
WORK = Path("/kaggle/working")
bundle = base64.b64decode("__BUNDLE__")
assert hashlib.sha256(bundle).hexdigest() == "__BUNDLE_SHA__"
with tarfile.open(fileobj=io.BytesIO(bundle)) as archive:
    archive.extractall(WORK, filter="data")
TASKS = WORK / "tasks.jsonl"
TASK_IDS = json.loads((WORK / "ab_tasks.json").read_text())
assert len(TASK_IDS) == len(set(TASK_IDS)) == __TASK_COUNT__
__MOUNT_TASKS__
assert hashlib.sha256(TASKS.read_bytes()).hexdigest() == "__TASK_SHA__"
AGENT = WORK / "arms" / "G_startup_lora"
matches = [p for p in Path("/kaggle/input").rglob("adapter_model.safetensors")
           if p.parent.name == "__ADAPTER_DATASET__"]
assert len(matches) == 1, ("Registered adapter dataset missing or ambiguous", matches)
source = matches[0].parent
assert hashlib.sha256(matches[0].read_bytes()).hexdigest() == "__ADAPTER_SHA__"
assert hashlib.sha256((source / "adapter_config.json").read_bytes()).hexdigest() == "__CONFIG_SHA__"
destination = AGENT / "adapters" / "__ADAPTER_NAME__"
destination.mkdir(parents=True, exist_ok=False)
for name in ("adapter_config.json", "adapter_model.safetensors"):
    shutil.copyfile(source / name, destination / name)
ADAPTERS = discover_adapters(str(AGENT), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
assert set(ADAPTERS.adapters) == {"__ADAPTER_NAME__"}
SNAPS = None
for candidate in Path("/kaggle/input").rglob(TASK_IDS[0] + ".tgz"):
    if all((candidate.parent / (task + ".tgz")).is_file() for task in TASK_IDS):
        SNAPS = candidate.parent
        break
if SNAPS is None:
    archives = sorted(Path("/kaggle/input").rglob("snapshots.tar"))
    assert len(archives) == 1, ("Snapshots missing or ambiguous", archives)
    SNAPS = Path("/tmp/tool_lora_p5_snapshots")
    SNAPS.mkdir()
    with tarfile.open(archives[0]) as archive:
        archive.extractall(SNAPS, filter="data")
assert all((SNAPS / (task + ".tgz")).is_file() for task in TASK_IDS)
models = [p for p in Path("/kaggle/input/models/google/gemma-4").rglob("config.json")
          if p.parent.name == "2" and p.parent.parent.name == "__MODEL__"]
assert len(models) == 1, ("Exact registered E4B version2 model missing or ambiguous", models)
MODEL_PATH = models[0].parent
native_config = json.loads(models[0].read_text())
native_context = native_config.get("text_config", native_config).get("max_position_embeddings")
assert type(native_context) is int and native_context >= __CONTEXT_LENGTH__, native_context
weights = [p for p in MODEL_PATH.glob("*.safetensors") if p.stat().st_size == 11513861828]
assert len(weights) == 1, ("Registered training-base weights missing", weights)
with weights[0].open("rb") as model_file:
    base_hash = hashlib.file_digest(model_file, "sha256").hexdigest()
assert base_hash == "19d89d2a4b3e401a3eae75ec08ab112810421a036c91d8c8226b686be7fe0c5d"
tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, local_files_only=True)
CONTEXT_PROBE_TOKEN_ID = tokenizer.encode("hello", add_special_tokens=False)[0]
SMOKE_PROMPT = tokenizer.apply_chat_template(
    [{"role": "user", "content":
      "A source file was read and its defect is understood. Explain the next safe coding action."}],
    tokenize=False, add_generation_prompt=True, enable_thinking=False)
sys.path.insert(0, str(WORK / "support"))
(WORK / "input_receipt.json").write_text(json.dumps({
    "tasks": len(TASK_IDS), "bundle_sha256": "__BUNDLE_SHA__",
    "native_context": native_context, "registered_context": __CONTEXT_LENGTH__,
    "base_sha256": base_hash, "adapter_sha256": "__ADAPTER_SHA__",
    "policy": "G_startup; fixer adapter only; verifier unchanged",
}, indent=2))
print("REGISTERED_INPUTS_OK", len(TASK_IDS), base_hash, "__ADAPTER_SHA__", flush=True)
"""
    mounted_tasks = """
matches = [p for p in Path("/kaggle/input").rglob("tasks.jsonl")
           if p.parent.name == "__TASK_DATASET__"]
assert len(matches) == 1, ("Registered task definition dataset missing or ambiguous", matches)
subset = {}
for line in matches[0].read_bytes().splitlines():
    if line.strip():
        task = json.loads(line)
        task_id = task["instance_id"]
        if task_id in TASK_IDS:
            assert task_id not in subset, ("Duplicate mounted task", task_id)
            subset[task_id] = task
assert set(subset) == set(TASK_IDS), "Mounted tasks missing registered IDs"
TASKS.write_bytes(b"".join((json.dumps(subset[task_id]) + "\\n").encode() for task_id in TASK_IDS))
""".strip()
    if repeat_benchmark and config_sha != previous["adapter_config_sha256"]:
        raise ValueError("Repeat benchmark must preserve the original adapter config")
    for name, value in {
        "__BUNDLE__": base64.b64encode(bundle).decode(), "__BUNDLE_SHA__": digest(bundle),
        "__MOUNT_TASKS__": mounted_tasks if evidence_seed else "",
        "__TASK_DATASET__": TASK_DATASET.split("/")[-1],
        "__TASK_SHA__": task_sha, "__ADAPTER_SHA__": adapter_sha,
        "__ADAPTER_DATASET__": adapter_dataset.split("/")[-1], "__ADAPTER_NAME__": adapter_name,
        "__CONFIG_SHA__": config_sha, "__MODEL__": MODEL,
        "__TASK_COUNT__": str(count),
        "__CONTEXT_LENGTH__": str(recovery_context if overflow_recovery else 32768),
    }.items():
        stage = stage.replace(name, value)
    template = json.loads((ROOT / "kaggle_pkg" / "push_memory_v10" / "memory.ipynb").read_text())
    invocation = ("run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,"
                  " control_agent=WORK / 'arms' / 'G_startup_base', rounds=2)\n" if controls else
                  "run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS)\n")
    if overflow_recovery:
        invocation = ("run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,"
                      " overflow_recovery=True, context_probe_token_id=CONTEXT_PROBE_TOKEN_ID,"
                      f" recovery_context={recovery_context})\n")
    if repeat_benchmark:
        invocation = ("run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,"
                      " control_agent=WORK / 'arms' / 'G_startup_base',"
                      f" rounds={REPEAT_ROUNDS}, repeat_benchmark=True)\n")
    if evidence_seed:
        invocation = ("run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,"
                      " evidence_seed=True)\n")
    notebook = {
        "nbformat": 4, "nbformat_minor": 5, "metadata": template["metadata"], "cells": [
            {"cell_type": "markdown", "id": "lora-intro", "metadata": {}, "source": [
                "# E4B p5 LoRA: three positive controls, paired two rounds\n" if controls else
                "# E4B p5 LoRA: full129 private diagnostic\n",
                ("G_startup base/p5, two paired rounds; verifier unchanged; no leaderboard submission.\n"
                 if controls else
                 "G_startup; fixer adapter only; verifier unchanged. One pass, no leaderboard submission.\n"),
                "Four tp1 L4 servers; 2000s task wall; "
                + ("2400s eval cap;12 executions total.\n" if controls else "12000s eval cap.\n"),
                "Native parser and repeatable adapter-effect gates must pass on every serving lane first.\n",
            ]},
            cell(guard, 1), cell("".join(template["cells"][2]["source"]), 2), cell(stage, 3),
            cell("from kaggle_pkg.tool_lora_runner import run\n" + invocation, 4),
        ],
    }
    metadata = json.loads((ROOT / "probe_lora_load" / "kernel-metadata.json").read_text())
    metadata.update(
        id="comfyops/e4b-tool-lora-p5-129", title="E4B tool LoRA p5 129",
        code_file="e4b-p5-full129.ipynb", is_private=True, enable_gpu=True,
        enable_internet=False, machine_shape="NvidiaL4",
        model_sources=["google/gemma-4/Other/gemma-4-e4b-it-qat-w4a16-ct/2"],
        dataset_sources=["metric/gemma-4-developer-agent-wheelhouse",
                         TASK_DATASET, "comfyops/gemma129-snapshots", adapter_dataset],
        docker_image=json.loads((ROOT / "kaggle_pkg" / "push_memory_v10" /
                                 "kernel-metadata.json").read_text())["docker_image"],
    )
    metadata.pop("id_no", None)
    if controls:
        metadata.update(id="comfyops/e4b-tool-lora-p5-controls", title="E4B tool LoRA p5 controls",
                        code_file="e4b-p5-controls.ipynb")
    if overflow_recovery:
        metadata.update(id=f"comfyops/e4b-tool-lora-p5-overflow{context_tag}",
                        title=f"E4B tool LoRA p5 overflow{context_tag}",
                        code_file=f"e4b-p5-overflow{context_tag}.ipynb")
        notebook["cells"][0]["source"] = [
            f"# E4B p5: all22 prior overflow tasks at{recovery_context} tokens\n",
            "Fixer p5; base verifier; unchanged policy and task caps. One task/GPU, four in flight.\n",
            "Stop after10 consecutive completions not verified solved; cancel active descendants.\n",
            "3600s eval cap;4800s platform cap. "
            f"Native{recovery_context}-token request/effect/parser gates before tasks.\n",
            "Selected failure recovery diagnostic, not a paired or leaderboard comparison.\n",
        ]
    if repeat_benchmark:
        metadata.update(id="comfyops/e4b-tool-lora-p5-repeat39", title="E4B tool LoRA p5 repeat39",
                        code_file="e4b-p5-repeat39.ipynb")
        notebook["cells"][0]["source"] = [
            "# E4B at 32K: base versus p5 repeat benchmark\n",
            "Historical score39 cohort, 16 paired rounds, 624 pairs (1,248 attempts).\n",
            "Both arms share G_startup; only the fixer uses the adapter in treatment.\n",
            "Four L4s; both members of each pair are dispatched together on one GPU.\n",
            "No context sweep, non-solve cutoff, or leaderboard submission.\n",
        ]
    if evidence_seed:
        metadata.update(id=SEED_SLUG, title="E4B evidence to edit seed39",
                        code_file="e4b-evidence-seed39.ipynb")
        notebook["cells"][0]["source"] = [
            "# E4B at 32K: evidence-to-edit seed diagnostic\n",
            "One adapter-only pass on the same historical score39 set as repeat39.\n",
            "G_startup is unchanged except for the fixer adapter. Verifier remains base.\n",
            "Four L4s; native serving gates before tasks. No fresh base arm or leaderboard submission.\n",
        ]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    registration = {
        "slug": metadata["id"], "notebook_sha256": digest(raw_notebook),
        "bundle_sha256": digest(bundle), "tasks_sha256": task_sha,
        "task_ids": ids, "arm_hashes": {"G_startup_lora": digest(json.dumps(arm_hashes, sort_keys=True).encode())},
        "baseline_file_hashes": baseline_hashes, "treatment_file_hashes": arm_hashes,
        "adapter_sha256": adapter_sha, "adapter_config_sha256": config_sha,
        "adapter_dataset": adapter_dataset,
        "notebook_seconds": 14400, "eval_seconds": 12000,
        "task_wall_timeout_seconds": 2000, "concurrency_per_gpu": 8,
        "task_limits": {"max_tool_calls": 80, "max_time_minutes": 30,
                        "max_turns": 200, "timeout_seconds": 300},
        "comparison": "User-requested single full129 G_startup diagnostic; p5 on fixer only. "
                      "Not the proposed paired repair gate; no adapter-off repair arm or sealed behavioral gate.",
        "criteria": {"unique_expected_tasks": 129, "real_grades_required": 129,
                     "serving_lanes_required": 4, "native_parser_each_lane": True,
                     "repeatable_nonzero_logprob_effect_each_lane": True,
                     "fixer_adapter_request_evidence": "per-task trace model/author receipts",
                     "verifier": "unchanged base model; flag any observed routing violation",
                     "timeouts_and_errors": "separate from repair failures; never invent grades"},
        "resources": "One private four-L4 allocation, at most4h platform wall/16 device-hours; "
                     "47.96 GPU quota hours observed before launch. No automatic retry or leaderboard submission.",
    }
    if controls:
        registration["arm_hashes"]["G_startup_base"] = digest(json.dumps(baseline_hashes, sort_keys=True).encode())
        registration.update(
            notebook_seconds=4800, eval_seconds=2400, rounds=2, positive_control_evidence=evidence,
            concurrency_per_gpu=3,
            comparison="User-requested next experiment: three historically16/16 E4B positive controls, "
                       "G_startup adapter off/on x two counterbalanced rounds =12 executions. "
                       "Both arms have identical prompts/tools/gate/caps; fixer adapter only.",
            criteria={"expected_executions": 12, "paired_task_rounds_required": 6,
                      "all_real_grades_required": True, "native_parser_each_lane": True,
                      "repeatable_nonzero_logprob_effect_each_lane": True,
                      "role_model_trace_audit": "base fixer+verifier base; adapter fixer p5, verifier base",
                      "report": "paired solves, base-only/adapter-only, errors and timeouts; no promotion/LB claim"},
            resources="After full129 terminates and only if its serving gates passed. One four-L4 "
                      "allocation,4800s platform wall/at most5.34 device-hours. Quota rechecked before push.",
        )
    if repeat_benchmark:
        registration["arm_hashes"]["G_startup_base"] = digest(json.dumps(baseline_hashes, sort_keys=True).encode())
        registration.update(
            max_model_len=32768, notebook_seconds=REPEAT_NOTEBOOK_SECONDS, eval_seconds=REPEAT_SECONDS,
            rounds=REPEAT_ROUNDS, concurrency_per_gpu=CONCURRENCY, historical_cohort=evidence,
            comparison="16 paired rounds on the historical score39 set at 32K. Compare concurrent "
                       "G_startup base and p5, differing only in the fixer adapter declaration.",
            criteria={"expected_pairs": 624, "expected_executions": 1248,
                      "serving_lanes_required": 4, "native_parser_each_lane": True,
                      "repeatable_nonzero_logprob_effect_each_lane": True,
                      "dispatch": "Both arms per task-round on one GPU, opposite arm start order alternated; "
                                  "seeded shuffle per round and at most four pairs per GPU",
                      "order_seed": REPEAT_SEED,
                      "primary": "Verified solves on each arm across the scheduled pairs. "
                                 "No decision if any pair is missing/unstarted, a global deadline interrupted "
                                 "an attempt, or a routing violation occurred.",
                      "positive_signal": "At least 16 net additional verified solves and one-sided task-level "
                                         "sign-flip p <= 0.05 (10,000 seeded draws).",
                      "report": "Per-task and per-round resolves, clean paired grades and discordance, "
                                "baseline regressions, overflow, ungraded errors and timeouts separately. "
                                "Not a held-out, equivalence, or leaderboard claim."},
            resources="Single private four-L4 allocation; max5h wall /20 device-hours, "
                      "16,800s evaluation deadline and 2,000s per-task wall. No automatic retry.",
        )
    if evidence_seed:
        registration.update(
            max_model_len=32768, notebook_seconds=EVIDENCE_NOTEBOOK_SECONDS,
            eval_seconds=EVIDENCE_EVAL_SECONDS, rounds=1, task_content="mounted",
            historical_cohort=evidence,
            comparison="One adapter-only pass on the exact repeat39 task definitions at 32K; "
                       "G_startup with the three-update evidence-to-edit seed on the fixer only. "
                       "Compare descriptively against full contemporaneous repeat39 rounds once collected. "
                       "No live base arm, promotion rule, held-out or leaderboard claim.",
            criteria={"expected_tasks": 39, "serving_lanes_required": 4,
                      "native_parser_each_lane": True, "repeatable_nonzero_logprob_effect_each_lane": True,
                      "verified_solve": "Completed, raw real grade, exit 0, no errors and audited fixer route",
                      "report": "Verified solve IDs, overlaps with historical solves, real grades, "
                                "overflows, timeouts, missing tasks and routing errors separately"},
            resources="Private four-L4 allocation, 4800s platform wall / at most 5.34 device-hours; "
                      "3600s evaluation deadline. Quota rechecked before push. No automatic retry.",
        )
    if overflow_recovery:
        registration.update(
            max_model_len=recovery_context, notebook_seconds=4800, eval_seconds=3600,
            concurrency_per_gpu=1, overflow_evidence=evidence,
            comparison=f"User-approved all22 prior p5 overflow tasks at{recovery_context} tokens; unchanged G_startup "
                       "fixer adapter and base verifier. Single diagnostic pass; lower concurrency "
                       "enforces stop control and confounds any pure context-effect claim.",
            criteria={"expected_tasks": 22, "native_parser_each_lane": True,
                      "repeatable_nonzero_logprob_effect_each_lane": True,
                      "full_window_adapter_probe": f"{recovery_context - 8} input token IDs "
                                                   "+8 output allowance on each lane",
                      "failure_streak_limit": 10, "failure_order": "record finalization under shared lock",
                      "failure": "Anything not verified solved, including unresolved/error/timeout or invalid routing",
                      "success": "Completed evaluator, real grade, resolved true, test exit0, no errors, audited p5 routing",
                      "stop_action": "Stop dispatch, cancel active evaluator process trees, persist results and stop servers",
                      "report": "Verified rescues, errors, cancelled/unstarted tasks and failure streak; no improvement/LB claim"},
            resources="One private four-L4 allocation; one task per GPU;3600s evaluation deadline, "
                      "4800s platform wall/at most5.34 device-hours. Quota checked before single push. "
                      "No automatic retry, model downloads or leaderboard submission.",
        )
        if recovery_context == 131072:
            preceding = json.loads((ROOT / "Outputs" / "kaggle_tool_lora_p5_overflow64k" /
                                    "package" / "registration.json").read_text())
            for key in ("tasks_sha256", "task_ids", "baseline_file_hashes", "treatment_file_hashes",
                        "adapter_sha256", "adapter_config_sha256", "task_limits",
                        "task_wall_timeout_seconds", "concurrency_per_gpu",
                        "notebook_seconds", "eval_seconds"):
                if registration[key] != preceding[key]:
                    raise ValueError(f"131K follow-up must preserve64K registration: {key}")
            registration["preceding_64k"] = {
                "slug": preceding["slug"], "notebook_sha256": preceding["notebook_sha256"],
                "context_tokens": preceding["max_model_len"],
                "submission_order": "User requested131072 submission after64K submission; overlap allowed",
            }
    destination.mkdir()
    (destination / metadata["code_file"]).write_bytes(raw_notebook)
    (destination / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (destination / "registration.json").write_text(json.dumps(registration, indent=2) + "\n")
    if seed_weights is not None:
        seed_upload.mkdir()
        for name in ("adapter_model.safetensors", "adapter_config.json"):
            shutil.copyfile(seed_weights.parent / name, seed_upload / name)
        dataset_metadata = {
            "title": "E4B evidence-to-edit seed pilot", "id": SEED_DATASET,
            "licenses": [{"name": "other"}],
            "description": "Mapped PEFT weights and configuration from the three-update synthetic "
                           "engineering pilot. Base weights are not included. Gemma terms apply; "
                           "no broader license is granted. Serving and repair lift remain unvalidated.",
        }
        (seed_upload / "dataset-metadata.json").write_text(json.dumps(dataset_metadata, indent=2) + "\n")
    return registration


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--positive-controls", action="store_true")
    parser.add_argument("--overflow-recovery", action="store_true")
    parser.add_argument("--recovery-context", type=int, choices=(65536, 131072), default=65536)
    parser.add_argument("--repeat-benchmark", action="store_true")
    parser.add_argument("--seed-run", type=Path, help="Completed Colab evidence-to-edit pilot directory")
    args = parser.parse_args()
    print(json.dumps(build(controls=args.positive_controls, overflow_recovery=args.overflow_recovery,
                           recovery_context=args.recovery_context, repeat_benchmark=args.repeat_benchmark,
                           seed_run=args.seed_run), indent=2))
