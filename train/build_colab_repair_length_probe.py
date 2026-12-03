"""Build a self-contained, inspect-first synthetic Colab length probe."""

import argparse
import hashlib
import json
from pathlib import Path

from .build_evidence_to_edit_notebook import PILOT_FILES, ROOT, notebook, source_hashes
from .colab_repair_length_probe import FULL_TOKENS, PREFIX_TOKENS, TAG, WALL_SECONDS


FILES = (*PILOT_FILES, "colab_evidence_to_edit_pilot.py", "colab_repair_length_probe.py")
INTRO = f"""# E4B synthetic long-context feasibility probe

Run All in **inspect** mode first. This tests a synthetic sequence with
{FULL_TOKENS:,} total tokens and {FULL_TOKENS - PREFIX_TOKENS:,} supervised
tokens, matching the largest current development example's shape. No repair
data, held-out answers, optimizer updates, adapter export or submission is
used. A pass establishes only this forward/backward shape on the selected L4.

For the separately approved single probe, select one NVIDIA L4, enter the
visible rate (maximum 2 CU/hour) and balance (at least 2.1 CU), set
`MODE = "probe"` and `APPROVAL = "run length probe"`. Set `DRIVE_CONSENT`
to `"ready"` when you are ready to approve the Drive prompt. This uses the
existing p5 model and environment cache. Set `ALLOW_DEPENDENCY_INSTALL = True`
only if you permit installing missing pinned public dependencies.

The job deadline is {WALL_SECONDS} seconds including setup (at most 2.1 CU at
the permitted rate); Colab may separately bill allocation and idle time.
Results are saved under `MyDrive/gemma_fasteval/lora_runs/{TAG}` without
overwriting an existing run. Disconnect the runtime after collecting results.
"""
SETTINGS = '''MODE = "inspect"  # inspect or probe
RATE_CU_PER_HOUR = None
AVAILABLE_CU = None
APPROVAL = ""
DRIVE_CONSENT = ""
ALLOW_DEPENDENCY_INSTALL = False
print(f"SETTINGS_OK: mode={MODE}", flush=True)
'''
START = '''from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time

if MODE not in ("inspect", "probe"):
    raise ValueError("Select inspect or probe.")
if {name: sha256(source.encode("utf-8")).hexdigest()
    for name, source in SOURCES.items()} != SOURCE_SHA256:
    raise ValueError("Embedded probe sources differ from the frozen source hashes.")
print("PROBE_INSPECT_OK: synthetic only; no optimizer updates; 12015 total / 4668 target tokens.",
      flush=True)
if MODE == "probe":
    started = time.monotonic()
    if DRIVE_CONSENT != "ready" and not Path("/content/drive/MyDrive").is_dir():
        raise RuntimeError('Set DRIVE_CONSENT = "ready" when ready for the Drive prompt.')
    with TemporaryDirectory(prefix="e4b-length-probe-") as directory:
        root = Path(directory)
        for name, source in SOURCES.items():
            (root / name).write_bytes(source.encode("utf-8"))
        sys.path.insert(0, directory)
        try:
            import colab_repair_length_probe as probe
            probe.check_inputs(RATE_CU_PER_HOUR, AVAILABLE_CU, APPROVAL)
            probe.physical_l4()
            drive_root = Path("/content/drive/MyDrive")
            if not drive_root.is_dir():
                from google.colab import drive
                drive.mount("/content/drive")
            if not drive_root.is_dir():
                raise RuntimeError("The Drive mount did not expose MyDrive.")
            probe.run(root, drive_root, RATE_CU_PER_HOUR, AVAILABLE_CU, APPROVAL,
                      ALLOW_DEPENDENCY_INSTALL is True, started)
        finally:
            sys.path.remove(directory)
'''


def build():
    sources = {name: (ROOT / name).read_text(encoding="utf-8") for name in FILES}
    document = notebook(sources)
    document["metadata"].pop("kaggle")
    overview, settings, payload, run = document["cells"]
    overview["source"] = INTRO.splitlines(keepends=True)
    settings["source"] = SETTINGS.splitlines(keepends=True)
    payload["source"] += ["SOURCE_SHA256 = " + repr(source_hashes(sources)) + "\n"]
    run["source"] = START.splitlines(keepends=True)
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = (json.dumps(build(), indent=1) + "\n").encode("utf-8")
    with args.out.open("xb") as stream:
        stream.write(data)
    print(f"Notebook SHA256: {hashlib.sha256(data).hexdigest()}")
