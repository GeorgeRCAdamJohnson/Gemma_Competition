"""Self-contained engineering pilot for the evidence-to-edit Kaggle notebook."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

if __package__:
    from . import packed_memory_lora
    from .evidence_to_edit_replay import FIXTURES, replay
    from .kaggle_evidence_to_edit import BASE_SHA, BASE_SLUG, MOUNT, WORK, digest, physical_l4, save, subprocess_job
    from .tool_state_data import call, native_history, reply, validate_native_rows
else:
    import packed_memory_lora
    from evidence_to_edit_replay import FIXTURES, replay
    from kaggle_evidence_to_edit import BASE_SHA, BASE_SLUG, MOUNT, WORK, digest, physical_l4, save, subprocess_job
    from tool_state_data import call, native_history, reply, validate_native_rows


TAG = "e4b-evidence-to-edit-seed-pilot"
STEPS = 3
MAX_WALL_SECONDS = 1800
MAX_LENGTH = 2048
ACCUMULATE = 4
EDIT_WHEEL = "adk_eval_core-0.1.0-py3-none-any.whl"
KAGGLE_WHEELHOUSE = MOUNT / "datasets" / "metric" / "gemma-4-developer-agent-wheelhouse"
KAGGLE_WHEELS = (
    "transformers-5.13.1-py3-none-any.whl",
    "compressed_tensors-0.15.0.1-py3-none-any.whl",
    "tokenizers-0.22.2-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    "safetensors-0.8.0-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    "loguru-0.7.3-py3-none-any.whl",
)
TOOLS = [
    {"type": "function", "function": {"name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required}}}
    for name, description, properties, required in (
        ("read_file", "Read a workspace file.", {"filepath": {"type": "string"}}, ["filepath"]),
        ("edit_file", "Replace a unique source span.", {key: {"type": "string"}
          for key in ("filepath", "old_string", "new_string")}, ["filepath", "old_string", "new_string"]),
    )
]


def pilot_rows():
    rows = []
    for index, fixture in enumerate(FIXTURES):
        path = "module.py"
        rows.append({
            "id": fixture.family, "family_id": fixture.family,
            "split": "validation" if index == len(FIXTURES) - 1 else "train",
            "role": "fixer", "tools": TOOLS,
            "messages": native_history([
                {"role": "system", "content": "Fix the issue with one native edit_file call. Preserve unrelated behavior."},
                {"role": "user", "content": fixture.issue},
                call("read_file", {"filepath": path}),
                reply("read_file", {"status": "ok", "filepath": path, "content": fixture.before}),
                call("edit_file", {"filepath": path, "old_string": fixture.anchor, "new_string": fixture.passing}),
            ]),
        })
    return rows


def train_child(run, base):
    from importlib.metadata import version

    import torch
    from transformers import AutoTokenizer

    names = ("torch", "transformers", "accelerate", "peft", "compressed-tensors", "safetensors", "jsonschema")
    save(run / "environment.json", {"python": platform.python_version(),
                                    "packages": {name: version(name) for name in names},
                                    "torch_cuda": torch.version.cuda})
    rows = pilot_rows()
    counts = validate_native_rows(rows)
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    encoded = [packed_memory_lora.encode(tokenizer, row, MAX_LENGTH) for row in rows]
    audit = {"training_ready": False, "split_counts": counts, "max_tokens": max(
        len(row["input_ids"]) for row in encoded), "purpose": "seed engineering only",
        "surface": "constructed read response; pinned native argument subset; not G_startup parity"}
    save(run / "data_audit.json", audit)
    ids = [row["id"] for row in encoded if row["split"] == "train"]
    packed_memory_lora.train(argparse.Namespace(
        base=base, out=run / "training", dataset=None, edit_prepared=(rows, audit, ids * STEPS),
        steps=STEPS, max_length=MAX_LENGTH, accumulate=ACCUMULATE, verify_build=True,
        validation_limit=None, engineering_pilot=True, exploratory_data=False,
        checkpoint_dir=run / "checkpoints", checkpoint_every=1, max_runtime_seconds=None,
    ))


def stage_wheels(supplements):
    wheels = [KAGGLE_WHEELHOUSE / name for name in KAGGLE_WHEELS]
    wheels.extend(supplements / name for name in ("accelerate-1.15.0-py3-none-any.whl", "peft-0.21.3-py3-none-any.whl"))
    missing = [path.name for path in wheels if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Mount metric/gemma-4-developer-agent-wheelhouse; missing wheels: {missing}")
    return wheels


def run_pilot(registration, supplements, *, mode, fixture_wheelhouse=KAGGLE_WHEELHOUSE):
    edit_core = fixture_wheelhouse / EDIT_WHEEL
    if not edit_core.is_file():
        raise FileNotFoundError("Attach the Kaggle competition wheelhouse. For local CPU checks set "
                                "FIXTURE_WHEELHOUSE to a directory containing the pinned edit-core wheel.")
    if digest(edit_core) != registration["fixture_replay"]["edit_core_sha256"]:
        raise ValueError("Pinned native edit-core wheel checksum mismatch")
    proof = replay(fixture_wheelhouse)
    if proof != registration["fixture_replay"]:
        raise ValueError("Replayed fixture results do not match the frozen registration")
    if mode == "cpu_check":
        print(f"CPU_CHECK_OK {len(proof['families'])} fixture families; no GPU or training started.", flush=True)
        return
    if mode != "pilot":
        raise ValueError("Select pilot or cpu_check")
    started = time.monotonic()
    deadline = started + MAX_WALL_SECONDS
    device = physical_l4()
    run = WORK / TAG
    run.mkdir(exist_ok=False)
    save(run / "registration.json", registration)
    save(run / "fixture_replay.json", proof)
    save(run / "runtime.json", {"device": device, "wall_cap_seconds": MAX_WALL_SECONDS,
                                "max_device_hours": MAX_WALL_SECONDS / 3600})
    outcome = {"status": "failed", "serving_validated": False, "capability_evaluation": False}
    try:
        wheels = stage_wheels(supplements)
        save(run / "wheel_hashes.json", {p.name: digest(p) for p in wheels})
        models = [path.parent for path in (MOUNT / "models/google/gemma-4").rglob("config.json")
                  if path.parent.name == "2" and path.parent.parent.name == BASE_SLUG]
        if len(models) != 1:
            raise RuntimeError("Mount google/gemma-4/Other/gemma-4-e4b-it-qat-w4a16-ct/2")
        base = models[0]
        if digest(base / "model.safetensors") != BASE_SHA:
            raise ValueError("Packed E4B model SHA256 mismatch")
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   PIP_CONFIG_FILE=os.devnull, PYTHONNOUSERSITE="1",
                   CUDA_VISIBLE_DEVICES=str(device["index"]))
        venv = supplements / "venv"
        subprocess_job([sys.executable, "-m", "venv", "--system-site-packages", str(venv)], deadline, env)
        python = str(venv / "bin" / "python")
        subprocess_job([python, "-m", "pip", "--isolated", "install", "--no-index", "--no-deps",
                        *map(str, wheels)], deadline, env)
        subprocess_job([python, "-u", str(Path(__file__)), "--run", str(run), "--base", str(base)],
                       deadline, env)
        report = json.loads((run / "training" / "report.json").read_text(encoding="utf-8"))
        if report["steps"] != STEPS or report["adapter_tensor_count"] != 132 or not all(
                report["engineering_verification"].get(k) is True for k in (
                    "reference_fidelity", "zero_adapter_equivalence", "adapter_effect", "native_reload_equivalence")):
            raise RuntimeError("Incomplete pilot or missing numerical gates")
        adapter = run / "training" / "adapter"
        adapter_sha = digest(adapter / "adapter_model.safetensors")
        if adapter_sha != report["adapter_sha256"]:
            raise ValueError("Exported adapter hash mismatch")
        outcome.update(status="pilot_trained_requires_serving_probe", steps=STEPS,
                       adapter_sha256=adapter_sha, adapter_config_sha256=digest(adapter / "adapter_config.json"),
                       peak_cuda_bytes=report["peak_cuda_bytes"])
        print("PILOT_COMPLETE", outcome, flush=True)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError) as exc:
        outcome["failure_type"] = type(exc).__name__
        raise
    finally:
        outcome["elapsed_seconds"] = time.monotonic() - started
        save(run / "outcome.json", outcome)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    args = parser.parse_args()
    train_child(args.run, args.base)
