"""Collect outputs of a kernel pushed directly with `kaggle kernels push` (no run_experiment receipt).

Reuses run_experiment.collect (8 parallel downloads, skips files already on disk, resumable).
usage: python -m kaggle_pkg._collect_pushed <owner/slug> <output_dir> [--version N]
"""
import argparse
from pathlib import Path

from kaggle_pkg.run_experiment import KaggleBackend, collect


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("slug")
    p.add_argument("output", type=Path)
    p.add_argument("--version", type=int, default=1)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    n = collect(KaggleBackend(), {"slug": a.slug, "version": a.version}, a.output)
    print("COLLECT_DONE", n)
    try:
        from kaggle_pkg.results_table import build
        print(build(a.output))
    except Exception as error:  # noqa: BLE001
        print("results table not built:", repr(error))


if __name__ == "__main__":
    main()
