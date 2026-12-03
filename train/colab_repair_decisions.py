"""Colab development pilot for the frozen repair-decision corpus."""

import argparse
from collections import Counter
from importlib.metadata import version
import io
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import zipfile

if __package__:
    from . import packed_memory_lora
    from .colab_evidence_to_edit_pilot import (BASE_SHA, MAX_CU, MAX_RATE, MAX_SECONDS, PACKAGES, physical_l4,
                                             rate_check, save, stage_environment_and_base, validate_run_tag, visible)
    from .tool_state_data import sha, validate_native_rows
else:
    import packed_memory_lora
    from colab_evidence_to_edit_pilot import (BASE_SHA, MAX_CU, MAX_RATE, MAX_SECONDS, PACKAGES, physical_l4,
                                            rate_check, save, stage_environment_and_base, validate_run_tag, visible)
    from tool_state_data import sha, validate_native_rows


TAG = "e4b-repair-decisions-v1"
RUN_TAG = TAG + "-colab-pilot"
STEPS = 3
ACCUMULATE = 4
CAP = 4096
RECIPE = {"optimizer_updates": STEPS, "batch": 1, "accumulation": ACCUMULATE, "token_cap": CAP,
          "seed": 42, "rank": 8, "alpha": 4, "learning_rate": 1e-5, "q_modules": 42, "v_modules": 24}
WALL_SECONDS = min(MAX_SECONDS, int(MAX_CU * 3600 / MAX_RATE))


def load_corpus(raw, expected_sha):
    if sha(raw) != expected_sha:
        raise ValueError("Corpus archive SHA256 differs from the frozen registration")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if sorted(names) != ["attestation.json", "train.jsonl", "validation.jsonl"]:
            raise ValueError("Only a train/validation archive is allowed; do not attach the replay audit")
        audit = json.loads(archive.read("attestation.json"))
        rows = []
        for split in ("train", "validation"):
            batch = [json.loads(line) for line in archive.read(f"{split}.jsonl").splitlines()]
            if not batch or any(row["split"] != split for row in batch):
                raise ValueError(f"Bad {split} split")
            rows.extend(batch)
    for row in rows:
        target = row["messages"][-1]
        calls = target.get("tool_calls", [])
        if (target["role"] != "assistant" or target.get("content") or len(calls) != 1
                or calls[0]["function"]["name"] != "edit_file"
                or row["family_id"] != row["id"]):
            raise ValueError(f"Expected one native edit target for {row['id']}")
    counts = dict(Counter(row["split"] for row in rows))
    lengths = audit["masked_prefix_total_tokens_by_id"]
    if (audit["dataset_id"] != TAG or counts != audit["family_counts"]
            or len(rows) != len(lengths) or {row["id"] for row in rows} != lengths.keys()
            or audit["replay_verified_twice_per_version"] != len(rows)
            or audit["sealed_count"] != 0 or audit["training_ready"] is not False
            or audit["serving_parity"] is not False or audit["max_length"] != CAP
            or any(not 0 < before < total <= CAP for before, total in lengths.values())):
        raise ValueError("Development corpus metadata does not match the preflight contract")
    return rows, audit


def pilot_draws(rows, lengths):
    ids = sorted(row["id"] for row in rows if row["split"] == "train")
    ids.sort(key=lambda i: lengths[i][1], reverse=True)
    longest, remaining = ids[0], ids[1:]
    return [longest, *random.Random(RECIPE["seed"]).sample(remaining, STEPS * ACCUMULATE - 1)]


def launch_checks(rate, available_cu, approval):
    rate_check(rate)
    if type(available_cu) not in (int, float) or not math.isfinite(available_cu) or available_cu < MAX_CU:
        raise ValueError(f"Enter a current displayed balance of at least {MAX_CU} CU")
    if approval != "run development pilot":
        raise ValueError('Set APPROVAL = "run development pilot" to allow this bounded GPU run')


def train_child(corpus, registration, base, run):
    from transformers import AutoTokenizer

    rows, audit = load_corpus(corpus.read_bytes(), registration["corpus_sha256"])
    if version("transformers") != audit["transformers_version"]:
        raise ValueError("Child tokenizer environment differs from the CPU audit")
    for name, checksum in audit["tokenizer_files"].items():
        if "/" in name or "\\" in name or sha((base / name).read_bytes()) != checksum:
            raise ValueError(f"Tokenizer/model configuration hash mismatch for {name}")
    validate_native_rows(rows)
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    lengths = {}
    for row in rows:
        encoded = packed_memory_lora.encode(tokenizer, row, CAP)
        lengths[row["id"]] = [encoded["prefix"], len(encoded["input_ids"])]
    if lengths != audit["masked_prefix_total_tokens_by_id"]:
        raise ValueError("Child token counts differ from the frozen CPU audit")
    draws = pilot_draws(rows, lengths)
    save(run / "training_draws.json", draws)
    packed_memory_lora.train(argparse.Namespace(
        base=base, out=run / "training", dataset=None, edit_prepared=(rows, audit, draws),
        steps=STEPS, max_length=CAP, accumulate=ACCUMULATE, verify_build=True, validation_limit=None,
        engineering_pilot=True, exploratory_data=False, checkpoint_dir=run / "checkpoints",
        checkpoint_every=1, max_runtime_seconds=None,
    ))


def run_colab(registration, root, corpus, drive_root, rate, available_cu, install, started):
    tag = validate_run_tag(registration["run_tag"])
    deadline = started + WALL_SECONDS
    if time.monotonic() >= deadline:
        raise TimeoutError("Launch deadline expired before the Colab job started")
    device = physical_l4()
    run = drive_root / "gemma_fasteval" / "lora_runs" / tag
    run.mkdir(exist_ok=False)
    save(run / "registration.json", registration)
    save(run / "runtime.json", {"device": device, "reported_cu_per_hour": rate, "reported_available_cu": available_cu,
                                "wall_cap_seconds": WALL_SECONDS, "job_cu_ceiling": MAX_CU})
    outcome = {"status": "incomplete", "serving_validated": False, "capability_evaluation": False}
    try:
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false", PYTHONNOUSERSITE="1",
                   CUDA_VISIBLE_DEVICES=str(device["index"]), PIP_CONFIG_FILE=os.devnull)
        with (run / "run.log").open("x", encoding="utf-8") as log:
            python, model = stage_environment_and_base(root, run, drive_root, deadline, env, log,
                                                       allow_dependency_install=install)
            visible([str(python), "-u", str(root / "colab_repair_decisions.py"), "child",
                     str(corpus), "--base", str(model), "--run", str(run)], deadline, env, log)
        report = json.loads((run / "training" / "report.json").read_bytes())
        adapter = run / "training" / "adapter"
        checksum = sha((adapter / "adapter_model.safetensors").read_bytes())
        gates = ("reference_fidelity", "zero_adapter_equivalence", "adapter_effect", "native_reload_equivalence")
        if (report["steps"] != STEPS or report["adapter_tensor_count"] != 132
                or checksum != report["adapter_sha256"]
                or not all(report["engineering_verification"].get(gate) is True for gate in gates)):
            raise ValueError("Pilot completed without passing the registered numerical/export gates")
        outcome.update(status="development_pilot_trained_requires_serving_probe", steps=report["steps"],
                       adapter_sha256=checksum, adapter_config_sha256=sha((adapter / "adapter_config.json").read_bytes()),
                       peak_cuda_bytes=report["peak_cuda_bytes"])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError) as exc:
        outcome.update(status="failed", failure_type=type(exc).__name__)
        raise
    finally:
        outcome["elapsed_seconds"] = time.monotonic() - started
        outcome["estimated_cu_at_entered_rate"] = outcome["elapsed_seconds"] * rate / 3600
        save(run / "outcome.json", outcome)
        print("COLAB_REPAIR_DECISIONS_END", outcome["status"], str(run), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("inspect", "gpu_precheck", "pilot", "child"))
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--drive", type=Path)
    parser.add_argument("--rate", type=float)
    parser.add_argument("--balance", type=float)
    parser.add_argument("--approval")
    parser.add_argument("--started", type=float)
    parser.add_argument("--allow-dependency-install", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    registration = json.loads((root / "registration.json").read_bytes())
    _, audit = load_corpus(args.corpus.read_bytes(), registration["corpus_sha256"])
    if args.mode == "inspect":
        print("CORPUS_OK", json.dumps({key: audit[key] for key in ("family_counts", "category_counts",
                                                                  "max_observed_tokens", "training_ready",
                                                                  "serving_parity", "sealed_count")}))
    elif args.mode == "child":
        train_child(args.corpus, registration, args.base, args.run)
    else:
        launch_checks(args.rate, args.balance, args.approval)
        if args.mode == "gpu_precheck":
            print("COLAB_L4_PREFLIGHT_OK", physical_l4(), flush=True)
        else:
            run_colab(registration, root, args.corpus, args.drive, args.rate, args.balance,
                      args.allow_dependency_install, args.started)
