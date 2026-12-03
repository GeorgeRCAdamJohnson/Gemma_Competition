"""Build the separate user-run Colab seed pilot without mounting Drive or starting a runtime."""
import argparse
import json
from pathlib import Path

from .build_evidence_to_edit_notebook import PILOT_FILES, ROOT, notebook, source_hashes
from .colab_evidence_to_edit_pilot import MAX_CU, MAX_RATE, MAX_SECONDS, PACKAGES, TAG, validate_run_tag
from .evidence_to_edit_pilot import BASE_SHA, STEPS
from .evidence_to_edit_replay import replay


INTRO = """# E4B evidence-to-edit: Colab engineering pilot

Select one **L4** and verify enough compute units (2.1 CU ceiling; rate at most
2.0 CU/hour). In the settings cell enter the displayed rate. For a fresh Drive
mount set `DRIVE_CONSENT = "ready"` and approve the prompt in the visible
notebook yourself. If Drive is already mounted, no new consent is requested.

Run All using the same account and Drive cache as p5. The notebook carries
the frozen fixtures and registration; no extra upload or model download.
It restores the p5 environment, installs exact public dependency pins only
if needed, then streams three updates and saves checkpoints, export and
receipts under `MyDrive/gemma_fasteval/lora_runs/e4b-evidence-to-edit-colab-seed-pilot`.
No existing output is overwritten. Disconnect the runtime after collection
to stop billing; the notebook does not disconnect or allocate it for you.

This is the five-family engineering pilot, not full-corpus training or
an evaluation. For a CPU-only check set `MODE = "cpu_check"` and specify
an already accessible `CPU_WHEELHOUSE` (no Drive prompt or GPU work).
"""
START = """import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

with TemporaryDirectory(prefix="e4b-edit-colab-") as directory:
    root = Path(directory)
    if {name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for name, text in SOURCES.items()} != REGISTRATION["source_files"]:
        raise ValueError("Frozen Colab source mismatch")
    for name, source in SOURCES.items():
        (root / name).write_bytes(source.encode("utf-8"))
    sys.path.insert(0, directory)
    try:
        import colab_evidence_to_edit_pilot as launcher
        if MODE == "cpu_check":
            launcher.check_fixtures(REGISTRATION, Path(CPU_WHEELHOUSE))
        elif MODE == "pilot":
            launcher.rate_check(RATE_CU_PER_HOUR)
            launcher.validate_run_tag(REGISTRATION["run_tag"])
            started = time.monotonic()
            drive_root = Path("/content/drive/MyDrive")
            if not drive_root.is_dir():
                if DRIVE_CONSENT != "ready":
                    raise RuntimeError('To mount Drive yourself, set DRIVE_CONSENT = "ready" and rerun.')
                launcher.physical_l4()
                from google.colab import drive
                drive.mount("/content/drive")
            launcher.run_colab(REGISTRATION, root, drive_root, RATE_CU_PER_HOUR, started)
        else:
            raise ValueError("Select pilot or cpu_check")
    finally:
        sys.path.remove(directory)
"""


def build(fixture_wheels, *, run_tag=TAG):
    run_tag = validate_run_tag(run_tag)
    sources = {name: (ROOT / name).read_text(encoding="utf-8")
               for name in (*PILOT_FILES, "colab_evidence_to_edit_pilot.py")}
    receipt = {"run_tag": run_tag, "platform": "Colab", "purpose": "disposable seed engineering pilot",
               "steps": STEPS, "base_sha256": BASE_SHA, "device": "NVIDIA L4", "device_count": 1,
               "max_seconds": MAX_SECONDS, "max_cu": MAX_CU, "max_rate": MAX_RATE,
               "packages": PACKAGES, "source_files": source_hashes(sources),
               "fixture_replay": replay(fixture_wheels)}
    document = notebook(sources)
    document["metadata"].pop("kaggle")
    overview, settings, payload, run = document["cells"]
    overview["source"] = INTRO.replace(TAG, run_tag).splitlines(keepends=True)
    settings["source"] = ['MODE = "pilot"\n', "RATE_CU_PER_HOUR = None\n",
                          'DRIVE_CONSENT = ""\n',
                          'CPU_WHEELHOUSE = "/content/drive/MyDrive/gemma_fasteval/wheelhouse"\n']
    payload["source"] += ["REGISTRATION = " + repr(receipt) + "\n"]
    run["source"] = START.splitlines(keepends=True)
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-wheels", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "colab_evidence_to_edit_pilot.ipynb")
    args = parser.parse_args()
    document = build(args.fixture_wheels)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(document, indent=1) + "\n")
    print(f"Created {args.out}")
