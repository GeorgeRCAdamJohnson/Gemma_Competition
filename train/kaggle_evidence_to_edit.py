"""Job entry point for the private, offline evidence-to-edit Kaggle notebook."""
import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import random
import re
import signal
import subprocess
import sys
import tempfile
import time

if __package__:
    from . import packed_memory_lora
    from .tool_state_data import validate_native_rows
else:
    import packed_memory_lora
    from tool_state_data import validate_native_rows


BASE_SHA = "19d89d2a4b3e401a3eae75ec08ab112810421a036c91d8c8226b686be7fe0c5d"
BASE_SLUG = "gemma-4-e4b-it-qat-w4a16-ct"
CAP = 4096
ACCUMULATE = 4
TRAIN_PACKAGES = {"torch", "transformers", "accelerate", "peft", "compressed-tensors",
                  "safetensors", "jsonschema"}
STEPS = {"pilot": 3, "train": 64}
SECONDS = {"preflight": 1800, "pilot": 1800, "train": 7200}
MOUNT = Path("/kaggle/input")
WORK = Path("/kaggle/working")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def verified(path, expected):
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"Missing file or hash mismatch: {path.name}")
    return path


def mounted(path):
    result = Path(path).resolve(strict=True)
    if not result.is_relative_to(MOUNT.resolve()):
        raise ValueError("All registered job inputs must be under /kaggle/input")
    return result


def positive_seconds(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def training_order(rows, count, seed=42):
    families = defaultdict(list)
    for row in rows:
        if row["split"] == "train":
            families[row["family_id"]].append(row["id"])
    if not families:
        raise ValueError("Missing training families")
    rng = random.Random(seed)
    family_ids = sorted(families)
    selected = []
    while len(selected) < count:
        rng.shuffle(family_ids)
        selected.extend(rng.choice(sorted(families[family])) for family in family_ids)
    return selected[:count]


def audit_rows(rows, surface, tokenizer):
    expected = {"id", "family_id", "source_group", "split", "slice_tags", "workspace_sha256",
                "messages", "tools", "provenance"}
    groups, families = defaultdict(set), defaultdict(set)
    encoded = {}
    for row in rows:
        if set(row) != expected or row["split"] not in ("train", "validation"):
            raise ValueError("Dataset must contain only model-facing train/validation records")
        for field in ("id", "family_id", "source_group"):
            if not isinstance(row[field], str) or not row[field]:
                raise ValueError(f"Missing {field}")
        provenance = row["provenance"]
        if (set(provenance) != {"revision", "license", "observation_sha256s"}
                or not provenance["revision"] or not provenance["license"]):
            raise ValueError("Missing or unexpected provenance metadata")
        messages = row["messages"]
        observations = [hashlib.sha256(msg["content"].encode("utf-8")).hexdigest()
                        for msg in messages if msg["role"] == "tool"]
        if (not re.fullmatch(r"[a-f0-9]{64}", row["workspace_sha256"])
                or not observations or observations != provenance["observation_sha256s"]):
            raise ValueError("Missing workspace hash or mismatched tool observation hashes")
        if (len(messages) < 5 or messages[0] != surface["system_message"]
                or row["tools"] != surface["tools"] or messages[1]["role"] != "user"):
            raise ValueError("Fixer prefix or native tool surface differs from registration")
        final = messages[-1]
        calls = final.get("tool_calls", [])
        if (final["role"] != "assistant" or final.get("content") or len(calls) != 1
                or calls[0]["function"]["name"] != "edit_file"):
            raise ValueError("Each target must be one native edit_file call without prose")
        split = row["split"]
        groups[split].add(row["source_group"])
        families[split].add(row["family_id"])
    model_rows = [{**row, "role": "fixer"} for row in rows]
    counts = validate_native_rows(model_rows)
    if groups["train"] & groups["validation"]:
        raise ValueError("Source groups leak across splits")
    for split, minimum in (("train", 80), ("validation", 20)):
        if len(families[split]) < minimum:
            raise ValueError(f"{split} requires {minimum} independent bug families")
    for row in model_rows:
        encoded[row["id"]] = packed_memory_lora.encode(tokenizer, row, CAP, enable_thinking=True)
    receipt = {"split_counts": counts, "families": {s: len(v) for s, v in families.items()},
               "source_groups": {s: len(v) for s, v in groups.items()},
               "slices": {s: dict(Counter(tag for row in rows if row["split"] == s
                                          for tag in row["slice_tags"])) for s in counts},
               "enable_thinking": True,
               "max_tokens": max(len(item["input_ids"]) for item in encoded.values())}
    return model_rows, encoded, receipt


def child_job(args):
    from transformers import AutoTokenizer

    reg = read(args.run / "registration.json")
    observed = {name: importlib.metadata.version(name) for name in reg["packages"]}
    if observed != reg["packages"] or observed.get("transformers") != "5.13.1":
        raise ValueError(f"Unexpected installed package versions: {observed}")
    save(args.run / "packages.json", observed)
    corpus = mounted(reg["corpus"])
    tokenizer = AutoTokenizer.from_pretrained(args.base, local_files_only=True)
    surface = read(corpus / "surface.json")
    rows = [json.loads(line) for line in (corpus / "data.jsonl").read_text(encoding="utf-8").splitlines()]
    model_rows, encoded, audit = audit_rows(rows, surface, tokenizer)
    audit["dataset_sha256"] = reg["corpus_files"]["data.jsonl"]
    saves = args.run / "data_audit.json"
    save(saves, audit)
    if reg["mode"] == "preflight":
        return

    ordered = training_order(model_rows, STEPS[reg["mode"]] * ACCUMULATE)
    longest = max((item for item in encoded.values() if item["split"] == "train"),
                  key=lambda item: len(item["input_ids"]))
    audit["max_train_tokens"] = len(longest["input_ids"])
    if reg["mode"] == "pilot":
        if audit["max_train_tokens"] < math.ceil(0.9 * CAP):
            raise ValueError("Pilot needs a real training row at or above 90% of the token cap")
        ordered[:ACCUMULATE] = [longest["id"]] * ACCUMULATE
    audit["training_order"] = ordered
    save(saves, audit)
    packed_memory_lora.train(argparse.Namespace(
        base=args.base, out=args.run / "training", dataset=corpus / "data.jsonl",
        edit_prepared=(model_rows, audit, ordered), steps=STEPS[reg["mode"]],
        max_length=CAP, accumulate=ACCUMULATE, verify_build=True, validation_limit=None,
        engineering_pilot=reg["mode"] == "pilot", exploratory_data=False,
        checkpoint_dir=None, checkpoint_every=None, max_runtime_seconds=None,
    ))


def verify_corpus(reg):
    corpus = mounted(reg["corpus"])
    expected = {"data.jsonl", "surface.json", "data_attestation.json"}
    if set(reg["corpus_files"]) != expected or {p.name for p in corpus.iterdir()} != expected:
        raise ValueError("Corpus mount may contain only the three model-facing files, no oracles")
    for name in expected:
        verified(mounted(corpus / name), reg["corpus_files"][name])
    attestation = read(corpus / "data_attestation.json")
    for name in ("data.jsonl", "surface.json"):
        if attestation.get("files", {}).get(name) != reg["corpus_files"][name]:
            raise ValueError("Attestation does not cover the frozen data and tool surface")
    for flag in ("non_security_and_licensed", "independent_of_benchmark", "split_overlap_checked",
                 "oracle_replays_passed", "served_surface_parity_passed", "no_sealed_inputs"):
        if attestation.get(flag) is not True:
            raise ValueError(f"Corpus attestation missing: {flag}")


def verify_pilot(reg):
    proof = read(verified(mounted(reg["pilot_receipt"]), reg["pilot_receipt_sha256"]))
    for pin in ("corpus_files", "base_files", "packages", "requirements_sha256", "source_files"):
        if proof.get(pin) != reg[pin]:
            raise ValueError(f"Pilot receipt does not match training pin: {pin}")
    if (proof.get("status") != "trained_requires_serving_probe" or proof.get("mode") != "pilot"
            or proof.get("steps") != 3 or proof.get("max_train_tokens", 0) < math.ceil(0.9 * CAP)):
        raise ValueError("A complete three-update pilot is required")
    gate = read(verified(mounted(reg["pilot_serving_receipt"]), reg["pilot_serving_receipt_sha256"]))
    if (gate.get("adapter_sha256") != proof["adapter_sha256"]
            or gate.get("adapter_config_sha256") != proof["adapter_config_sha256"]
            or gate.get("base_sha256") != BASE_SHA or gate.get("vllm") != "0.19.1"
            or any(gate.get(k) is not True for k in ("native_parser", "adapter_effect", "correct_routing"))):
        raise ValueError("Pilot needs a passing native vLLM gate bound to the exact adapter")
    setup, update, wall = (proof.get(key) for key in
                           ("non_update_seconds", "max_update_seconds", "elapsed_seconds"))
    if (not all(positive_seconds(value) for value in (setup, update, wall))
            or 1.2 * (setup + STEPS["train"] * update) >= reg["max_seconds"]):
        raise ValueError("Pilot timings do not support the registered training budget")


def subprocess_job(command, deadline, env):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Notebook work budget exhausted")
    with subprocess.Popen(command, env=env, start_new_session=True) as process:
        try:
            result = process.wait(remaining)
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
    if result:
        raise subprocess.CalledProcessError(result, command)


def physical_l4():
    output = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,name,memory.total", "--format=csv,noheader,nounits"],
        text=True, timeout=15,
    )
    devices = [line.split(",", 2) for line in output.splitlines() if line.strip()]
    if len(devices) != 1 or devices[0][1].strip() != "NVIDIA L4":
        raise RuntimeError(f"One physical NVIDIA L4 required; saw {output.strip()}")
    index, name, mib = devices[0]
    return {"index": int(index), "name": name.strip(), "memory_mib": int(mib)}


def run_child(sources, deadline, env, requirements, wheelhouse, run, base):
    with tempfile.TemporaryDirectory(prefix="e4b-edit-build-") as directory:
        build = Path(directory)
        for name, code in sources.items():
            (build / name).write_bytes(code.encode("utf-8"))
        subprocess_job([sys.executable, "-m", "venv", str(build / "venv")], deadline, env)
        python = build / "venv" / "bin" / "python"
        subprocess_job([str(python), "-m", "pip", "--isolated", "install", "--no-index",
                        "--only-binary=:all:", "--require-hashes", "--find-links", str(wheelhouse),
                        "-r", str(requirements)], deadline, env)
        subprocess_job([str(python), "-u", str(build / "kaggle_evidence_to_edit.py"),
                        "--run", str(run), "--base", str(base)], deadline, env)


def run_notebook(registration, registration_sha, mode, sources):
    if not registration_sha:
        print("BLOCKED: build with a frozen registration from the evidence-to-edit spec; no job started.")
        return
    started = time.monotonic()
    reg = read(verified(mounted(registration), registration_sha))
    seconds = reg["max_seconds"]
    tag = reg["run_tag"]
    if (reg["mode"] != mode or not positive_seconds(seconds) or seconds > SECONDS[mode]
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", tag)):
        raise ValueError("Invalid run mode, wall cap, or run tag")
    if mode != "preflight":
        quota = reg.get("unreserved_gpu_hours")
        if (reg.get("allocated_device_count") != 1 or not positive_seconds(quota)
                or quota < seconds / 3600 or reg.get("launch_approved") is not True):
            raise ValueError("A preregistered one-L4 cap and verified available quota are required")
    run = WORK / tag
    run.mkdir(exist_ok=False)
    save(run / "registration.json", reg)
    outcome = {"mode": mode, "status": "incomplete", "serving_validated": False}
    try:
        device = physical_l4() if mode != "preflight" else None
        save(run / "runtime.json", {"device": device, "wall_cap_seconds": seconds,
                                   "registered_unreserved_gpu_hours": reg.get("unreserved_gpu_hours")})
        if reg["source_files"] != {name: hashlib.sha256(code.encode("utf-8")).hexdigest()
                                   for name, code in sources.items()}:
            raise ValueError("Notebook source differs from registration")
        verify_corpus(reg)
        if mode == "train":
            verify_pilot(reg)
        models = [path.parent for path in (MOUNT / "models/google/gemma-4").rglob("config.json")
                  if path.parent.name == "2" and path.parent.parent.name == BASE_SLUG]
        if len(models) != 1:
            raise ValueError("Mount exactly one copy of the registered E4B QAT model version 2")
        base = mounted(models[0])
        if reg["base_files"].get("model.safetensors") != BASE_SHA:
            raise ValueError("Packed checkpoint SHA256 mismatch with the registered E4B base")
        if set(reg["base_files"]) != {p.name for p in base.iterdir()}:
            raise ValueError("Unpinned tokenizer, config, or model input")
        for name, checksum in reg["base_files"].items():
            verified(mounted(base / name), checksum)
        requirements = verified(mounted(reg["requirements"]), reg["requirements_sha256"])
        wheelhouse = mounted(reg["wheelhouse"])
        if not TRAIN_PACKAGES <= set(reg["packages"]) or not wheelhouse.is_dir():
            raise ValueError("A pinned training stack and offline wheelhouse are required")
        for line in requirements.read_text(encoding="utf-8").replace("\\\n", " ").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and not re.fullmatch(
                    r"[\w.-]+==[\w.!+-]+(?:\s+--hash=sha256:[a-f0-9]{64})+", line):
                raise ValueError("Wheel lock must contain only exact versions with SHA256 wheel hashes")
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX="1", PYTHONNOUSERSITE="1")
        env["CUDA_VISIBLE_DEVICES"] = "" if device is None else str(device["index"])
        deadline = started + seconds
        run_child(sources, deadline, env, requirements, wheelhouse, run, base)
        if mode == "preflight":
            outcome["status"] = "passed_cpu_preflight"
        else:
            result = read(run / "training" / "report.json")
            if (result["steps"] != STEPS[mode] or result["adapter_tensor_count"] != 132
                    or not all(result["engineering_verification"].get(k) is True for k in
                               ("reference_fidelity", "zero_adapter_equivalence", "adapter_effect",
                                "native_reload_equivalence"))):
                raise ValueError("Training did not finish with all numerical gates")
            metrics = run / "training" / "curve.jsonl"
            updates = [json.loads(line)["elapsed_seconds"] for line in
                       metrics.read_text(encoding="utf-8").splitlines()]
            adapter = run / "training" / "adapter"
            outcome.update(
                status="trained_requires_serving_probe", steps=result["steps"],
                adapter_sha256=digest(verified(adapter / "adapter_model.safetensors", result["adapter_sha256"])),
                adapter_config_sha256=digest(adapter / "adapter_config.json"),
                max_update_seconds=max(updates), non_update_seconds=time.monotonic() - started - sum(updates),
                max_train_tokens=read(run / "data_audit.json")["max_train_tokens"],
                peak_cuda_bytes=result["peak_cuda_bytes"],
                **{k: reg[k] for k in ("source_files", "packages", "requirements_sha256",
                                       "base_files", "corpus_files")},
            )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError) as exc:
        outcome.update(status="failed", failure_type=type(exc).__name__)
        raise
    finally:
        outcome["elapsed_seconds"] = time.monotonic() - started
        save(run / "outcome.json", outcome)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--base", required=True, type=Path)
    child_job(parser.parse_args())
