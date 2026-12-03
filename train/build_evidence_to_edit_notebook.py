"""Generate a self-contained Kaggle training notebook, without uploading or launching it."""
import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parent
FILES = ("kaggle_evidence_to_edit.py", "packed_memory_lora.py", "packed_lora_checks.py",
         "tool_state_data.py")
PILOT_FILES = (*FILES, "evidence_to_edit_pilot.py", "evidence_to_edit_replay.py")
SUPPLEMENT_NAMES = ("accelerate-1.15.0-py3-none-any.whl", "peft-0.21.3-py3-none-any.whl")
DEFAULT_OUTPUT = ROOT / "kaggle_evidence_to_edit.ipynb"
INTRO = """# E4B evidence-to-edit LoRA

Independent, non-security fixes only. This notebook is separate from repeat39 and
does not mount p5, competition tasks, test oracles, or sealed examples.

- **Preflight** checks the frozen corpus, data attestations, native template and masks on CPU.
- **Pilot** makes three disposable updates and measures fidelity, memory, and time.
- **Train** makes 64 fresh updates only after the pilot and a separate native serving probe pass.

Use a private notebook with Internet off. The unregistered template does not
allocate work. For a registered job, generate a fresh notebook from the verified
configuration, and set the matching accelerator and wall cap before launch.
A training export must still pass the native serving probe and held-out repair
evaluation in separate jobs. See the repository's evidence-to-edit spec.
"""
START = """from types import ModuleType
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if REGISTRATION_SHA256 is None:
    print("BLOCKED: no frozen registration; no preflight, training, or GPU work started.")
else:
    with TemporaryDirectory(prefix="e4b-edit-notebook-") as staging:
        for name, source in SOURCES.items():
            (Path(staging) / name).write_text(source, encoding="utf-8")
        sys.path.insert(0, staging)
        try:
            runner = ModuleType("_registered_e4b_edit_notebook")
            source = SOURCES["kaggle_evidence_to_edit.py"]
            exec(compile(source, "kaggle_evidence_to_edit.py", "exec"), runner.__dict__)
            runner.run_notebook(REGISTRATION, REGISTRATION_SHA256, MODE, SOURCES)
        finally:
            sys.path.remove(staging)
"""
PILOT_INTRO = """# E4B evidence-to-edit: runnable engineering pilot

On Kaggle, make this a **private notebook with Internet off**, attach:

- Model `google/gemma-4/Other/gemma-4-e4b-it-qat-w4a16-ct/2`
- Dataset `metric/gemma-4-developer-agent-wheelhouse`

Select **one NVIDIA L4**, then Run All (30 minutes / 0.5 device-hours max).
If your account only offers four L4s, do not start this one-L4 job.
No Drive, manual registration, separate corpus upload, or secret is required.
`MODE = "cpu_check"` replays fixtures and stops before allocation or training;
for a local check, set `FIXTURE_WHEELHOUSE` to your cached wheel directory.

The pilot runs three fresh updates on four original repair families, with
one validation family. Actual edit-core replay, held-out NLL, checkpoints,
and mapped PEFT export are saved under `e4b-evidence-to-edit-seed-pilot`.
This is an engineering check only: its abbreviated tool surface is not
G_startup, the export still needs a serving probe, and no repair-lift or
leaderboard claim follows. The full-corpus training notebook stays separate.

The two small bundled supplemental wheels are the unmodified public Apache 2.0
Accelerate and PEFT distributions with their license files intact.
"""
PILOT_START = """import base64
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

with TemporaryDirectory(prefix="e4b-evidence-pilot-") as directory:
    root = Path(directory)
    if {name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for name, text in SOURCES.items()} != REGISTRATION["source_files"]:
        raise ValueError("Notebook source differs from the frozen pilot registration")
    for name, text in SOURCES.items():
        (root / name).write_bytes(text.encode("utf-8"))
    for name, encoded in WHEELS.items():
        raw = base64.b64decode(encoded, validate=True)
        if hashlib.sha256(raw).hexdigest() != REGISTRATION["bundled_wheels"][name]:
            raise ValueError(f"Bundled wheel checksum mismatch: {name}")
        (root / name).write_bytes(raw)
    sys.path.insert(0, directory)
    try:
        import evidence_to_edit_pilot as pilot
        pilot.run_pilot(REGISTRATION, root, mode=MODE, fixture_wheelhouse=Path(FIXTURE_WHEELHOUSE))
    finally:
        sys.path.remove(directory)
"""


def source_files():
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in FILES}


def source_hashes(sources):
    return {name: hashlib.sha256(code.encode("utf-8")).hexdigest() for name, code in sources.items()}


def pilot_notebook(fixture_wheels, supplemental):
    from .evidence_to_edit_pilot import BASE_SHA, KAGGLE_WHEELHOUSE, MAX_WALL_SECONDS, STEPS, TAG
    from .evidence_to_edit_replay import replay

    sources = {name: (ROOT / name).read_text(encoding="utf-8") for name in PILOT_FILES}
    wheels = {name: (supplemental / name).read_bytes() for name in SUPPLEMENT_NAMES}
    registration = {
        "run_tag": TAG, "purpose": "disposable engineering pilot; not training-ready",
        "base_sha256": BASE_SHA, "device": "NVIDIA L4", "device_count": 1,
        "max_wall_seconds": MAX_WALL_SECONDS, "steps": STEPS,
        "source_files": source_hashes(sources), "fixture_replay": replay(fixture_wheels),
        "bundled_wheels": {name: hashlib.sha256(raw).hexdigest() for name, raw in wheels.items()},
    }
    document = notebook(sources)
    overview, settings, payload, run = document["cells"]
    overview["source"] = PILOT_INTRO.splitlines(keepends=True)
    settings["source"] = (
        f'MODE = "pilot"\nFIXTURE_WHEELHOUSE = {KAGGLE_WHEELHOUSE.as_posix()!r}\n'
    ).splitlines(keepends=True)
    payload["source"] += [
        "REGISTRATION = " + repr(registration) + "\n", "WHEELS = {\n",
        *(f"    {name!r}: {base64.b64encode(raw).decode()!r},\n" for name, raw in wheels.items()),
        "}\n",
    ]
    run["source"] = PILOT_START.splitlines(keepends=True)
    return document


def notebook(sources, *, mode="preflight", registration=None, mounted_path=None):
    checksum = None
    if registration is not None:
        raw = registration.read_bytes()
        config = json.loads(raw)
        if config["mode"] != mode or config["source_files"] != source_hashes(sources):
            raise ValueError("Registration does not bind this mode and these notebook sources")
        target = PurePosixPath(mounted_path or "")
        if not target.is_relative_to("/kaggle/input") or ".." in target.parts:
            raise ValueError("Specify the frozen registration path under /kaggle/input")
        checksum = hashlib.sha256(raw).hexdigest()
    elif mode != "preflight" or mounted_path:
        raise ValueError("Only the inactive preflight template can be built without registration")

    def cell(cell_type, name, source):
        result = {"cell_type": cell_type, "id": name, "metadata": {}, "source": source.splitlines(keepends=True)}
        if cell_type == "code":
            result.update(execution_count=None, outputs=[])
        return result

    settings = f"MODE = {mode!r}\nREGISTRATION = {mounted_path!r}\nREGISTRATION_SHA256 = {checksum!r}\n"
    payload = "SOURCES = {\n" + "".join(f"    {name!r}: {code!r},\n" for name, code in sources.items()) + "}\n"
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                     "language_info": {"name": "python"}, "kaggle": {"isInternetEnabled": False}},
        "cells": [cell("markdown", "overview", INTRO), cell("code", "settings", settings),
                  cell("code", "frozen-source", payload), cell("code", "run-selected-job", START)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--mode", choices=("preflight", "pilot", "train"), default="preflight")
    parser.add_argument("--registration", type=Path)
    parser.add_argument("--mounted-registration")
    parser.add_argument("--print-source-hashes", action="store_true")
    parser.add_argument("--seed-pilot", action="store_true")
    parser.add_argument("--fixture-wheels", type=Path)
    parser.add_argument("--pilot-supplement", type=Path)
    args = parser.parse_args()
    sources = source_files()
    if args.print_source_hashes:
        print(json.dumps(source_hashes(sources), indent=2))
        return
    if args.seed_pilot:
        if not (args.fixture_wheels and args.pilot_supplement) or args.out == DEFAULT_OUTPUT:
            parser.error("--seed-pilot requires both wheel directories and a new explicit --out")
        document = pilot_notebook(args.fixture_wheels, args.pilot_supplement)
    else:
        document = notebook(sources, mode=args.mode, registration=args.registration,
                            mounted_path=args.mounted_registration)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(document, indent=1) + "\n")
    print(f"Created {args.out}")


if __name__ == "__main__":
    main()
