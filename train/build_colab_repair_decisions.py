"""Build an inspect-first Colab notebook with the frozen development corpus embedded."""

import argparse
import base64
import json
from pathlib import Path

from .build_evidence_to_edit_notebook import PILOT_FILES, ROOT, notebook, source_hashes
from .colab_repair_decisions import BASE_SHA, MAX_CU, MAX_RATE, PACKAGES, RECIPE, RUN_TAG, WALL_SECONDS, load_corpus
from .kaggle_evidence_to_edit import digest


DATA = ROOT / "data" / "repair-decisions-v1"
INTRO = """# E4B repair decisions v1 — Colab development pilot

**Run All on CPU first.** The settings cell prints `SETTINGS_OK`; the final
cell prints `CORPUS_OK` after verification. The notebook embeds the training/validation dataset
and verifies the frozen archive and source hashes. No upload or Drive mount is
needed for inspection. You can point `DATASET_PATH` at a separate copy of the
same ZIP; other versions and the separate replay-audit ZIP are refused.

This corpus has 24 training and 8 validation families from one original
authoring lineage. It uses two native tools, not full G_startup. The registered
pilot makes **three** fresh LoRA updates on 12 distinct train families and
measures NLL on all eight validation rows. This tests the data/training path,
not improvement on the competition. No sealed holdout, full-context memory
test, or 64-update launch is available in this notebook.

To run the pilot yourself:

1. Confirm one **NVIDIA L4**. Check the visible rate (at most **2.0 CU/hour**)
   and available balance (at least **2.1 CU**). One launch, no retry.
2. Set `MODE = "pilot"`, enter those two values, and set
   `APPROVAL = "run development pilot"`. If Drive is not mounted, set
   `DRIVE_CONSENT = "ready"` only when you're ready to approve the prompt
   yourself. If needed and approved, set `ALLOW_DEPENDENCY_INSTALL = True`
   to allow matching the registered package versions in a fresh cached venv.
3. Run All using the existing p5 Drive cache. The launch cell gives the job
   up to **3,780 seconds**, including mount/setup; Colab can separately bill
   allocation and idle time. Collect `outcome.json`, `run.log`, the training
   report and adapter from `MyDrive/gemma_fasteval/lora_runs/e4b-repair-decisions-v1-colab-pilot`.
   The job won't overwrite that path. After collection, disconnect and delete
   the runtime to stop idle billing. The export still needs a serving probe.
"""
SETTINGS = '''MODE = "inspect"  # inspect or pilot
DATASET_PATH = None  # optional path to the exact train/validation ZIP
RATE_CU_PER_HOUR = None
AVAILABLE_CU = None
APPROVAL = ""
DRIVE_CONSENT = ""
ALLOW_DEPENDENCY_INSTALL = False
print(f"SETTINGS_OK: mode={MODE}. Continue to the final cell (or Run All).", flush=True)
'''
START = '''from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import os
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

def run_visible(args):
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as process:
        try:
            for line in process.stdout:
                print(line, end="", flush=True)
            status = process.wait()
        except KeyboardInterrupt:
            if process.poll() is None:
                try:
                    if os.name == "nt":
                        process.terminate()
                    else:
                        process.send_signal(signal.SIGINT)
                except ProcessLookupError:
                    pass
            raise
        if status:
            raise subprocess.CalledProcessError(status, args)

print(f"NOTEBOOK_START: checking frozen inputs (mode={MODE})", flush=True)
if MODE not in ("inspect", "pilot"):
    raise ValueError("This notebook supports inspect or the bounded development pilot only.")
if sha256(REGISTRATION_BYTES).hexdigest() != REGISTRATION_SHA256:
    raise ValueError("Notebook registration hash mismatch.")
import json
registration = json.loads(REGISTRATION_BYTES)
if {name: sha256(source.encode()).hexdigest() for name, source in SOURCES.items()} != registration["source_files"]:
    raise ValueError("Notebook source hash mismatch.")

started = time.monotonic()
with TemporaryDirectory(prefix="colab-repair-decisions-") as directory:
    root = Path(directory)
    for name, source in SOURCES.items():
        (root / name).write_bytes(source.encode())
    (root / "registration.json").write_bytes(REGISTRATION_BYTES)
    corpus = root / "training-inputs.zip"
    corpus.write_bytes(b64decode(CORPUS, validate=True) if DATASET_PATH is None else Path(DATASET_PATH).read_bytes())
    command = [sys.executable, "-u", str(root / "colab_repair_decisions.py")]
    run_visible([*command, "inspect", str(corpus)])
    if MODE == "pilot":
        drive_root = Path("/content/drive/MyDrive")
        if not drive_root.is_dir() and DRIVE_CONSENT != "ready":
            raise RuntimeError('When you are ready for a Drive prompt, set DRIVE_CONSENT = "ready" and rerun.')
        if RATE_CU_PER_HOUR is None or AVAILABLE_CU is None:
            raise ValueError("Enter the visible Colab rate and balance before launch.")
        billing = ["--rate", str(RATE_CU_PER_HOUR), "--balance", str(AVAILABLE_CU), "--approval", APPROVAL]
        run_visible([*command, "gpu_precheck", str(corpus), *billing])
        if not drive_root.is_dir():
            from google.colab import drive
            drive.mount("/content/drive")
        if not drive_root.is_dir():
            raise RuntimeError("The Drive mount did not expose MyDrive.")
        extra = ["--allow-dependency-install"] if ALLOW_DEPENDENCY_INSTALL is True else []
        run_visible([*command, "pilot", str(corpus), *billing,
                     "--drive", str(drive_root), "--started", str(started), *extra])
'''


def build(corpus, receipts):
    checksum = digest(corpus)
    raw = corpus.read_bytes()
    _, audit = load_corpus(raw, checksum)
    if digest(receipts) != audit["replay_audit_zip_sha256"]:
        raise ValueError("Local replay audit does not match the dataset")
    sources = {name: (ROOT / name).read_text(encoding="utf-8")
               for name in (*PILOT_FILES, "colab_evidence_to_edit_pilot.py", "colab_repair_decisions.py")}
    registration = {
        "run_tag": RUN_TAG, "platform": "Colab", "purpose": "disposable development training pilot",
        "hypothesis": "Replay-verified native edit labels pass Colab tokenizer, numerical and adapter export checks",
        "promotion_allowed": False, "device": "NVIDIA L4", "device_count": 1,
        "max_cu_per_hour": MAX_RATE, "job_cu_ceiling": MAX_CU, "max_seconds": WALL_SECONDS,
        "automatic_retry": False, "base_sha256": BASE_SHA, "packages": PACKAGES, "recipe": RECIPE,
        "corpus_sha256": checksum, "replay_audit_zip_sha256": audit["replay_audit_zip_sha256"],
        "family_counts": audit["family_counts"], "source_files": source_hashes(sources),
    }
    encoded = (json.dumps(registration, sort_keys=True, indent=2) + "\n").encode()
    from hashlib import sha256
    document = notebook(sources)
    document["metadata"].pop("kaggle")
    overview, settings, payload, run = document["cells"]
    overview["source"] = INTRO.splitlines(keepends=True)
    settings["source"] = SETTINGS.splitlines(keepends=True)
    payload["source"] += ["REGISTRATION_BYTES = " + repr(encoded) + "\n",
                          "REGISTRATION_SHA256 = " + repr(sha256(encoded).hexdigest()) + "\n",
                          "CORPUS = " + repr(base64.b64encode(raw).decode()) + "\n"]
    run["source"] = START.splitlines(keepends=True)
    return document, encoded


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--out", type=Path, default=ROOT / "colab_repair_decisions_v1_visible.ipynb")
    parser.add_argument("--registration-out", type=Path, required=True)
    args = parser.parse_args()
    document, registration = build(args.data / "repair-train-validation-v1.zip", args.data / "replay-audit-v1.zip")
    if args.registration_out.exists() and args.registration_out.read_bytes() != registration:
        raise ValueError(f"Existing registration differs: {args.registration_out}")
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(document, indent=1) + "\n")
    if not args.registration_out.exists():
        with args.registration_out.open("xb") as stream:
            stream.write(registration)
    print(f"Notebook SHA256: {digest(args.out)}")
    print(f"Registration SHA256: {digest(args.registration_out)}")
