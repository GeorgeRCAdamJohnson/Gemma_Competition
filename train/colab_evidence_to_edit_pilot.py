"""Foreground Colab launcher for the frozen evidence-to-edit engineering pilot."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

if __package__:
    from .evidence_to_edit_pilot import EDIT_WHEEL, STEPS
    from .evidence_to_edit_replay import replay
    from .kaggle_evidence_to_edit import BASE_SHA, digest, physical_l4, save
else:
    from evidence_to_edit_pilot import EDIT_WHEEL, STEPS
    from evidence_to_edit_replay import replay
    from kaggle_evidence_to_edit import BASE_SHA, digest, physical_l4, save


TAG = "e4b-evidence-to-edit-colab-seed-pilot"
PACKAGES = {"torch": "2.10.0", "transformers": "5.13.1", "compressed-tensors": "0.15.0.1",
            "peft": "0.21.3", "accelerate": "1.15.0", "safetensors": "0.8.0", "jsonschema": "4.26.0"}
MAX_SECONDS = 3900
MAX_CU = 2.1
MAX_RATE = 2.0
MODEL_SEGMENTS = ("gemma-4-developer-agent-cache", "models", "google", "gemma-4", "Other",
                  "gemma-4-e4b-it-qat-w4a16-ct", "2")
WEIGHT_SIZE = 11513861828


def rate_check(rate):
    if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 < rate <= MAX_RATE:
        raise ValueError(f"Enter the current visible Colab L4 rate (greater than 0, at most {MAX_RATE} CU/h)")


def validate_run_tag(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", tag):
        raise ValueError("Use a lowercase, path-safe Colab run tag (1 to 80 characters)")
    return tag


def check_fixtures(registration, wheelhouse):
    pinned = registration["fixture_replay"]
    if digest(wheelhouse / EDIT_WHEEL) != pinned["edit_core_sha256"]:
        raise ValueError("Cached edit-core wheel differs from the frozen pilot")
    result = replay(wheelhouse)
    if result != pinned:
        raise ValueError("Fixture replay differs from the frozen pilot")
    print(f"CPU_CHECK_OK {len(result['families'])} fixture families", flush=True)
    return result


def visible(command, deadline, env, log):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Colab budget expired before starting the next command")
    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, start_new_session=True, encoding="utf-8", errors="replace") as process:
        expired = threading.Event()

        def stop():
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

        def on_timeout():
            expired.set()
            stop()

        timer = threading.Timer(remaining, on_timeout)
        timer.daemon = True
        timer.start()
        try:
            assert process.stdout is not None
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            status = process.wait()
            if expired.is_set():
                raise TimeoutError(f"Colab deadline stopped {command[0]}")
            if status:
                raise subprocess.CalledProcessError(status, command)
        finally:
            timer.cancel()
            stop()
            process.wait()


def python_versions(python, deadline, env):
    probe = (
        "import importlib.metadata as m, json, sys\n"
        "out = {}\n"
        "for name in sys.argv[1:]:\n"
        "    try: out[name] = m.version(name).split('+', 1)[0]\n"
        "    except m.PackageNotFoundError: out[name] = None\n"
        "print(json.dumps(out))\n"
    )
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Colab budget expired before environment verification")
    return json.loads(subprocess.check_output([str(python), "-c", probe, *PACKAGES], env=env,
                                             text=True, timeout=min(remaining, 60)))


def stage_environment_and_base(source_root, output, drive_root, deadline, env, log, *,
                               allow_dependency_install=True, allow_existing_peft_repair=False):
    archive = drive_root / "gemma_fasteval" / "colab_env" / "colab_env.tar"
    model_source = drive_root.joinpath(*MODEL_SEGMENTS)
    if (model_source / "model.safetensors").stat().st_size != WEIGHT_SIZE:
        raise ValueError("Unexpected cached E4B checkpoint size")
    python = Path("/content/venv/bin/python")
    if not python.is_file() and Path("/content/venv").exists():
        raise FileExistsError("Refusing to overwrite an incomplete /content/venv; use a fresh runtime")
    if not python.is_file() and not archive.is_file():
        raise FileNotFoundError(f"Missing p5 environment snapshot: {archive}")
    local_bytes = sum(path.stat().st_size for path in model_source.rglob("*") if path.is_file())
    archive_bytes = archive.stat().st_size if not python.is_file() else 0
    if shutil.disk_usage(source_root).free < local_bytes + archive_bytes + 8 * 2**30:
        raise OSError("Not enough local storage for the cached environment and model copy")
    if not python.is_file():
        print("RESTORING_P5_ENVIRONMENT", flush=True)
        visible(["tar", "-xf", str(archive), "-C", "/"], deadline, env, log)
    installed = python_versions(python, deadline, env)
    if installed != PACKAGES:
        missing = [f"{name}=={version}" for name, version in PACKAGES.items() if installed[name] != version]
        if archive_bytes == 0 and not (
            allow_existing_peft_repair and missing == [f"peft=={PACKAGES['peft']}"]
        ):
            raise ValueError(f"Existing Colab environment differs from p5: {installed}; use a fresh runtime")
        if not allow_dependency_install:
            raise ValueError(f"Environment needs explicit install approval for: {missing}")
        print("PINNING_PUBLIC_P5_DEPENDENCIES", missing, flush=True)
        visible([str(python), "-m", "pip", "--isolated", "install", "--index-url",
                 "https://pypi.org/simple", "--timeout", "60", "--retries", "1", *missing],
                deadline, env, log)
        installed = python_versions(python, deadline, env)
        if installed != PACKAGES:
            raise ValueError(f"Restored environment differs from p5: {installed}")
    save(output / "environment_preflight.json", installed)
    model = source_root / "model"
    print("STAGING_PINNED_E4B", flush=True)
    visible(["cp", "-a", str(model_source), str(model)], deadline, env, log)
    verify = ("import hashlib,sys; f=open(sys.argv[1],'rb'); "
              "assert hashlib.file_digest(f,'sha256').hexdigest()==sys.argv[2], 'Model SHA256 mismatch'")
    visible([str(python), "-c", verify, str(model / "model.safetensors"), BASE_SHA], deadline, env, log)
    return python, model


def run_colab(registration, source_root, drive_root, rate, started):
    rate_check(rate)
    tag = validate_run_tag(registration["run_tag"])
    # Keep the p5 ceiling even when the user reports a lower rate.
    deadline = started + min(MAX_SECONDS, int(MAX_CU * 3600 / MAX_RATE))
    device = physical_l4()
    cache = drive_root / "gemma_fasteval"
    proof = check_fixtures(registration, cache / "wheelhouse")
    if (drive_root.joinpath(*MODEL_SEGMENTS) / "model.safetensors").stat().st_size != WEIGHT_SIZE:
        raise ValueError("Unexpected cached E4B checkpoint size")
    output = cache / "lora_runs" / tag
    output.mkdir(exist_ok=False)
    save(output / "registration.json", registration)
    save(output / "fixture_replay.json", proof)
    save(output / "runtime.json", {"device": device, "reported_cu_per_hour": rate,
                                   "wall_cap_seconds": deadline - started, "cap_cu": MAX_CU})
    outcome = {"status": "failed", "serving_validated": False, "capability_evaluation": False}
    try:
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false",
                   CUDA_VISIBLE_DEVICES=str(device["index"]), PIP_CONFIG_FILE=os.devnull)
        with (output / "run.log").open("x", encoding="utf-8") as log:
            python, model = stage_environment_and_base(source_root, output, drive_root, deadline, env, log)
            visible([str(python), "-u", str(source_root / "evidence_to_edit_pilot.py"),
                     "--run", str(output), "--base", str(model)], deadline, env, log)
        result = json.loads((output / "training" / "report.json").read_text(encoding="utf-8"))
        mapped = output / "training" / "adapter"
        if (result["steps"] != STEPS or result["adapter_tensor_count"] != 132
                or not all(result["engineering_verification"].get(name) is True for name in
                           ("reference_fidelity", "zero_adapter_equivalence", "adapter_effect",
                            "native_reload_equivalence"))
                or digest(mapped / "adapter_model.safetensors") != result["adapter_sha256"]):
            raise ValueError("Colab pilot did not complete all registered training/export gates")
        outcome.update(status="pilot_trained_requires_serving_probe", steps=STEPS,
                       adapter_sha256=result["adapter_sha256"],
                       adapter_config_sha256=digest(mapped / "adapter_config.json"),
                       peak_cuda_bytes=result["peak_cuda_bytes"])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError) as exc:
        outcome["failure_type"] = type(exc).__name__
        raise
    finally:
        outcome["elapsed_seconds"] = time.monotonic() - started
        outcome["estimated_cu_at_entered_rate"] = outcome["elapsed_seconds"] * rate / 3600
        save(output / "outcome.json", outcome)
        print("COLAB_PILOT_END", outcome["status"], str(output), flush=True)
