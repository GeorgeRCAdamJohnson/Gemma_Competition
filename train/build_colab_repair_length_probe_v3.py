"""Build the separate, inspect-first checkpointed-loss Colab probe."""

import argparse
import hashlib
import json
from pathlib import Path

from . import build_colab_repair_length_probe as v2_builder
from .build_evidence_to_edit_notebook import ROOT, notebook, source_hashes
from .chunked_repair_loss_v1 import CHUNK_TOKENS, LOSS_VERSION
from .colab_repair_length_probe import FULL_TOKENS, PREFIX_TOKENS, WALL_SECONDS
from .colab_repair_length_probe_v3 import TAG


FILES = (*v2_builder.FILES, "chunked_repair_loss_v1.py", "colab_repair_length_probe_v3.py")
INTRO = f"""# E4B synthetic long-context feasibility probe v3

Run All in **inspect** mode first. This tests the same synthetic {FULL_TOKENS:,}
total / {FULL_TOKENS - PREFIX_TOKENS:,} supervised token geometry as v2, using
`{LOSS_VERSION}` with checkpointed {CHUNK_TOKENS}-token loss chunks. No repair
data, held-out answers, optimizer updates, adapter export or submission is used.
A pass establishes only this forward/backward shape on the selected L4.

For a separately approved single probe, select one NVIDIA L4, enter the visible
rate (maximum 2 CU/hour) and balance (at least 2.1 CU), set `MODE = "probe"`
and `APPROVAL = "run chunked length probe"`. Set `DRIVE_CONSENT = "ready"`
when ready to approve the Drive prompt. This uses the existing p5 model and
environment cache. Set `ALLOW_DEPENDENCY_INSTALL = True` only if you permit
installing missing pinned public dependencies.

The deadline is {WALL_SECONDS} seconds including setup (at most 2.1 CU at
the permitted rate); Colab may separately bill allocation and idle time.
Results are saved under `MyDrive/gemma_fasteval/lora_runs/{TAG}` without
overwriting an existing run. Disconnect the runtime after collecting results.
"""


def build():
    sources = {name: (ROOT / name).read_text(encoding="utf-8") for name in FILES}
    document = notebook(sources)
    document["metadata"].pop("kaggle")
    overview, settings, payload, run = document["cells"]
    overview["source"] = INTRO.splitlines(keepends=True)
    settings["source"] = v2_builder.SETTINGS.splitlines(keepends=True)
    payload["source"] += ["SOURCE_SHA256 = " + repr(source_hashes(sources)) + "\n"]
    start = v2_builder.START.replace(
        "import colab_repair_length_probe as probe",
        "import colab_repair_length_probe_v3 as probe",
    )
    if start == v2_builder.START:
        raise ValueError("Original probe launch import changed")
    run["source"] = start.splitlines(keepends=True)
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = (json.dumps(build(), indent=1) + "\n").encode("utf-8")
    with args.out.open("xb") as stream:
        stream.write(data)
    print(f"Notebook SHA256: {hashlib.sha256(data).hexdigest()}")
