"""Build N identical CPU-only Kaggle kernels for the filesystem-order probe (separate sessions = separate machines).

usage: python -m kaggle_pkg._build_fs_order_probe --copies 5
Outputs/fs-order-probe/pkg_<k>/ each with kernel-metadata.json + notebook embedding fs_order_probe.py and the mined
commands. No GPU, no internet, no model, no submission.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "Outputs" / "fs-order-probe"


def build(copies):
    probe = (ROOT / "kaggle_pkg" / "fs_order_probe.py").read_text(encoding="utf-8")
    commands = json.loads((OUT / "probe_commands.json").read_text(encoding="utf-8"))
    code = (
        "import json, types\n"
        f"PROBE_SRC = {probe!r}\n"
        f"COMMANDS = json.loads({json.dumps(commands)!r})\n"
        "mod = types.ModuleType('fs_order_probe')\n"
        "exec(compile(PROBE_SRC, 'fs_order_probe.py', 'exec'), mod.__dict__)\n"
        "mod.main(COMMANDS)\n"
    )
    for k in range(1, copies + 1):
        slug = f"comfyops/fs-order-probe-{k}"
        d = OUT / f"pkg_{k}"
        d.mkdir(parents=True, exist_ok=True)
        nb = {"nbformat": 4, "nbformat_minor": 5,
              "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                           "language_info": {"name": "python"}},
              "cells": [{"cell_type": "markdown", "id": "intro", "metadata": {},
                         "source": [f"# Filesystem-order probe, copy {k}\n",
                                    "CPU only. Replays mined agent search commands on all 129 task snapshots.\n"]},
                        {"cell_type": "code", "id": "probe", "metadata": {}, "execution_count": None,
                         "outputs": [], "source": code.splitlines(keepends=True)}]}
        (d / "fs-order-probe.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
        meta = {"id": slug, "title": f"FS Order Probe {k}", "code_file": "fs-order-probe.ipynb",
                "language": "python", "kernel_type": "notebook", "is_private": True, "enable_gpu": False,
                "enable_tpu": False, "enable_internet": False, "dataset_sources": ["comfyops/gemma129-snapshots"],
                "kernel_sources": [], "competition_sources": [], "model_sources": []}
        (d / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        print(slug, d, hashlib.sha256(code.encode()).hexdigest()[:12])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--copies", type=int, default=5)
    build(p.parse_args().copies)
