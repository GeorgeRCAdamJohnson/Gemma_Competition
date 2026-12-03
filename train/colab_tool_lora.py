"""Freeze and execute one consent-gated, budgeted Colab tool-state LoRA build."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time
import traceback


MODEL_SHA = "19d89d2a4b3e401a3eae75ec08ab112810421a036c91d8c8226b686be7fe0c5d"


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)


def prepare(destination, *, attempt="p2", max_seconds=7200, max_cu=4.0,
            dataset_dir=None, steps=3, validation_limit=None):
    if not re.fullmatch(r"p[0-9]+", attempt) or int(attempt[1:]) < 2:
        raise ValueError("Attempt must be p2 or a higher numbered fresh attempt")
    if not 900 <= max_seconds <= 7200 or not 0 < max_cu <= 4.0:
        raise ValueError("Budget must be <=7200 seconds and <=4CU")
    exploratory = dataset_dir is not None
    if steps <= 0 or (not exploratory and steps > 3):
        raise ValueError("Engineering pilots permit only1-3 steps; use an explicit exploratory dataset")
    if validation_limit is not None and (not exploratory or validation_limit <= 0):
        raise ValueError("A positive validation limit is only supported for exploratory training")
    tag = "e4b_tool_lora_20261117_" + attempt
    session = "e4b-tool-lora-20261117-" + attempt
    remote = "/content/tool_lora_20261117_" + attempt
    repository = Path(__file__).resolve().parents[1]
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    files = {}
    for name in ("packed_memory_lora.py", "packed_lora_checks.py", "tool_state_data.py",
                 "colab_tool_lora.py", "requirements_packed_memory.txt"):
        files[name] = repository / "train" / name
    dataset_root = dataset_dir if exploratory else repository / "train" / "data" / "e4b_tool_state_pilot"
    for name in ("data.jsonl", "manifest.json", "tokenization_receipt.json", "execution_receipts.json"):
        files[f"data/{name}"] = dataset_root / name
    manifest = json.loads(files["data/manifest.json"].read_text())
    if sha(files["data/data.jsonl"]) != manifest["dataset_sha256"]:
        raise ValueError("Dataset manifest hash mismatch")
    if exploratory:
        audit = json.loads(files["data/tokenization_receipt.json"].read_text())
        if (audit["dataset_sha256"] != manifest["dataset_sha256"]
                or audit["transformers_version"] != "5.13.1"
                or audit["accepted"] != sum(manifest["counts"].values())
                or audit["rejected"] or audit["max_length"] != 2048):
            raise ValueError("Exploratory dataset failed the exact tokenizer preflight")
        if steps * 4 > manifest["counts"]["train"]:
            raise ValueError("Training steps exceed one pass of the training split")
        if validation_limit is not None and validation_limit > manifest["counts"]["validation"]:
            raise ValueError("Validation limit exceeds the validation split")
    config = {
        "run_tag": tag, "session": session, "remote_root": remote,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": {name: sha(path) for name, path in files.items()},
        "gpu": "L4", "max_seconds": max_seconds, "max_cu": max_cu, "max_rate": 2.0,
        "steps": steps, "accumulation": 4, "max_length": 2048,
        "exploratory_data": exploratory, "validation_limit": validation_limit,
        "model_sha256": MODEL_SHA,
        "purpose": ("Exploratory synthetic adapter; not training-ready or a repair-gain claim."
                    if exploratory else "Engineering build only; no repair-gain claim."),
        "criteria": ["supported-reference fidelity >=99% top1, KL<=1e-3",
                     "zero-adapter logit delta <=0.05",
                     f"{steps} finite nonzero-gradient optimizer updates",
                     "nonzero adapter on/off logits",
                     "native-adapter reload logit delta <=0.05"],
        "serving_validated": False,
    }
    destination.mkdir(parents=True, exist_ok=False)
    package = destination / "bundle.tar"
    with tarfile.open(package, "w") as archive:
        for name, path in files.items():
            archive.add(path, arcname=name)
        raw = json.dumps(config, indent=2).encode()
        member = tarfile.TarInfo("run.json")
        member.size = len(raw)
        archive.addfile(member, io.BytesIO(raw))
    config["bundle_sha256"] = sha(package)
    write_json(destination / "registration.json", config)
    (destination / "stage.py").write_text(
        "import hashlib, json, pathlib, runpy, sys, tarfile\n"
        f"root = pathlib.Path({remote!r})\n"
        "bundle = pathlib.Path('/content/tool_lora_bundle.tar')\n"
        f"assert hashlib.sha256(bundle.read_bytes()).hexdigest() == {config['bundle_sha256']!r}\n"
        "root.mkdir(exist_ok=False)\n"
        "with tarfile.open(bundle) as archive:\n"
        "    archive.extractall(root, filter='data')\n"
        "sys.argv = [str(root / 'colab_tool_lora.py'), '--start', str(root)]\n"
        "result = runpy.run_path(sys.argv[0], run_name='__main__')\n",
        encoding="utf-8",
    )
    (destination / "status.py").write_text(
        "import pathlib, runpy, sys\n"
        f"root = pathlib.Path({remote!r})\n"
        "sys.argv = [str(root / 'colab_tool_lora.py'), '--status', str(root)]\n"
        "result = runpy.run_path(sys.argv[0], run_name='__main__')\n",
        encoding="utf-8",
    )
    with (repository / "GEMMA_EXPERIMENT_LOG.md").open("a", encoding="utf-8") as stream:
        stream.write(
            f"\n\n### {config['created_at']} - PRE-REGISTER Colab {tag}\n\n"
            f"Prepared only: one L4, <={max_seconds} monitored seconds or{max_cu}CU. "
            "Fresh user ready approval is required before each new attempt; no automatic retry/relaunch. "
            "Visible terminal Drive consent. Recheck actual balance/rate before allocation.\n"
            f"Registration: `{destination.resolve()}`; bundle SHA256 `{config['bundle_sha256']}`.\n"
            f"Dataset SHA256 `{manifest['dataset_sha256']}`; {steps} updates, accumulation4, length2048, "
            f"q/v rank8/alpha4 LR1e-5; exploratory={exploratory}, validation_limit={validation_limit}. "
            f"Dataset readiness={manifest.get('training_ready')}; no capability or leaderboard claim.\n"
            f"Criteria: `{json.dumps(config['criteria'])}`. Serving compatibility remains unverified; "
            "no leaderboard submission. Any failed gate stops this job. Original p1 preserved.\n"
        )
    return config


def verify_files(root, config):
    for name, expected in config["files"].items():
        if sha(root / name) != expected:
            raise ValueError(f"Uploaded file hash mismatch: {name}")


def worker(root):
    config = json.loads((root / "run.json").read_text())
    output = Path("/content/drive/MyDrive/gemma_fasteval/lora_runs") / config["run_tag"]
    start = time.monotonic()
    state = {"state": "running", "run_tag": config["run_tag"]}
    owns_output = False
    try:
        verify_files(root, config)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite {output}")
        output.mkdir(parents=True)
        owns_output = True
        write_json(output / "registration.json", config)
        hardware = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True, timeout=30,
        ).strip().splitlines()
        if len(hardware) != 1 or "L4" not in hardware[0]:
            raise RuntimeError(f"Expected one L4, received {hardware}")
        print("ALLOCATED_GPUS", hardware, flush=True)
        source = (Path("/content/drive/MyDrive") / "gemma-4-developer-agent-cache" / "models"
                  / "google" / "gemma-4" / "Other" / "gemma-4-e4b-it-qat-w4a16-ct" / "2")
        if (source / "model.safetensors").stat().st_size != 11513861828:
            raise ValueError("Unexpected cached checkpoint size")
        print("RESTORING_ENVIRONMENT", flush=True)
        subprocess.run(["tar", "-xf", "/content/drive/MyDrive/gemma_fasteval/colab_env/colab_env.tar",
                        "-C", "/"], check=True, timeout=900)
        python = "/content/venv/bin/python"
        check = (
            "import importlib.util,json;"
            "print(json.dumps([n for n in ['peft','accelerate','compressed_tensors','safetensors','jsonschema'] "
            "if importlib.util.find_spec(n) is None]))"
        )
        missing = json.loads(subprocess.check_output([python, "-c", check], text=True, timeout=60))
        if missing:
            print("MISSING_DEPENDENCIES", missing, flush=True)
            subprocess.run([python, "-m", "pip", "install", "-r", str(root / "requirements_packed_memory.txt")],
                           check=True, timeout=600)
        environment = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                           TOKENIZERS_PARALLELISM="false", PYTHONUNBUFFERED="1")
        versions = subprocess.check_output([python, "-m", "pip", "freeze"], text=True, timeout=60)
        (output / "environment.txt").write_text(versions, encoding="utf-8")
        print("NATIVE_TOKENIZER_PREFLIGHT_BEFORE_WEIGHT_STAGING", flush=True)
        subprocess.run(
            [python, str(root / "tool_state_data.py"), "--audit-dataset",
             str(root / "data" / "data.jsonl"), "--tokenizer", str(source),
             "--audit-report", str(output / "native_tokenization_receipt.json")],
            env=environment, check=True, timeout=300,
        )
        subprocess.run(
            [python, "-c",
             "from transformers import AutoTokenizer; from packed_lora_checks import reference_inputs; "
             "import sys; t=AutoTokenizer.from_pretrained(sys.argv[1],local_files_only=True); "
             "x=reference_inputs(t); print('REFERENCE_PROMPT_LENGTHS', [v.shape[1] for v in x], flush=True)",
             str(source)],
            cwd=str(root), env=environment, check=True, timeout=120,
        )
        print("STAGING_PACKED_CHECKPOINT", flush=True)
        shutil.copytree(source, root / "model")
        if sha(root / "model" / "model.safetensors") != config["model_sha256"]:
            raise ValueError("Packed checkpoint SHA256 mismatch")
        print("PACKED_CHECKPOINT_SHA256_OK", flush=True)
        command = [
            python, str(root / "packed_memory_lora.py"), "--base", str(root / "model"),
            "--out", str(root / "pilot"), "--dataset", str(root / "data" / "data.jsonl"),
            "--steps", str(config["steps"]), "--accumulate", str(config["accumulation"]),
            "--max-length", str(config["max_length"]), "--verify-build",
        ]
        if config["exploratory_data"]:
            command.append("--exploratory-data")
            command.extend(["--checkpoint-dir", str(output / "checkpoints"), "--checkpoint-every", "1"])
            if config["validation_limit"] is not None:
                command.extend(["--validation-limit", str(config["validation_limit"])])
        else:
            command.append("--engineering-pilot")
        remaining = config["max_seconds"] - 600 - (time.monotonic() - start)
        if remaining <= 300:
            raise TimeoutError("Preparation left no safe training and export window")
        training_budget = int(remaining - 300)
        command.extend(["--max-runtime-seconds", str(training_budget)])
        print("REGISTERED_TRAINING_SECONDS", training_budget, flush=True)
        print("TRAINING_COMMAND", command, flush=True)
        subprocess.run(command, env=environment, check=True, timeout=remaining)
        report = json.loads((root / "pilot" / "report.json").read_text())
        state.update(state="training_complete" if config["exploratory_data"] else "engineering_complete",
                     report=report, warning="Native adapter built/reloaded. Competition serving is NOT validated.")
    except Exception as error:
        state.update(state="failed", error=str(error), traceback=traceback.format_exc())
        print("LORA_JOB_FAILED", state, flush=True)
    finally:
        state["seconds"] = round(time.monotonic() - start, 2)
        pilot = root / "pilot"
        if owns_output:
            if pilot.exists():
                shutil.copytree(pilot, output / "pilot", dirs_exist_ok=False)
            shutil.copyfile(root / "job.log", output / "job.log")
            write_json(output / "status.json", state)
        write_json(root / "terminal.json", state)
        with tarfile.open(root / "results.tar", "w") as archive:
            archive.add(root / "terminal.json", arcname="status.json")
            for name in ("job.log", "run.json", "pilot"):
                path = root / name
                if path.exists():
                    archive.add(path, arcname=name)
        write_json(root / "status.json", state)
        print("LORA_JOB_END", state["state"], flush=True)
    if state["state"] == "failed":
        raise SystemExit(1)


def start_worker(root):
    config = json.loads((root / "run.json").read_text())
    verify_files(root, config)
    if not Path("/content/drive/MyDrive/gemma_fasteval").is_dir():
        raise RuntimeError("Drive not mounted")
    if (root / "pid").exists() or (root / "job.log").exists():
        raise FileExistsError("This worker already started; do not retry")
    with (root / "job.log").open("x") as stream:
        process = subprocess.Popen(
            [sys.executable, __file__, "--worker", str(root)],
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
        )
    identity = Path(f"/proc/{process.pid}/stat").read_text()
    (root / "pid").write_text(json.dumps({"pid": process.pid, "stat": identity}))
    print("LORA_JOB_STARTED", process.pid, config["run_tag"], flush=True)


def status(root):
    path = root / "status.json"
    if path.exists():
        print("LORA_TERMINAL_STATUS", path.read_text(), flush=True)
    else:
        identity = json.loads((root / "pid").read_text())
        current = Path(f"/proc/{identity['pid']}/stat")
        if not current.exists():
            raise RuntimeError("Worker disappeared without a terminal receipt")
        before = identity["stat"].rsplit(")", 1)[1].split()
        after = current.read_text().rsplit(")", 1)[1].split()
        if before[19] != after[19] or after[0] == "Z":
            raise RuntimeError("Worker identity changed or exited without a terminal receipt")
        print("LORA_JOB_RUNNING", flush=True)
    log = root / "job.log"
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - 4000))
        print(stream.read().decode("utf-8", "replace"), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("prepare", "start", "worker", "status"):
        mode.add_argument("--" + name, type=Path)
    parser.add_argument("--attempt", default="p2")
    parser.add_argument("--max-seconds", type=int, default=7200)
    parser.add_argument("--max-cu", type=float, default=4.0)
    parser.add_argument("--dataset-dir", type=Path)
    parser.add_argument("--steps", type=int, default=3)
    parser.add_argument("--validation-limit", type=int)
    args = parser.parse_args()
    if args.prepare:
        print(json.dumps(prepare(args.prepare, attempt=args.attempt,
                                 max_seconds=args.max_seconds, max_cu=args.max_cu,
                                 dataset_dir=args.dataset_dir, steps=args.steps,
                                 validation_limit=args.validation_limit), indent=2))
    elif args.start:
        start_worker(args.start)
    elif args.worker:
        worker(args.worker)
    else:
        status(args.status)
