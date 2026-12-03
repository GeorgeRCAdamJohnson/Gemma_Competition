"""Freeze a new notebook using the v8 arms and per-task isolation."""
import argparse
import ast
import hashlib
import json
from pathlib import Path

from kaggle_pkg import _build_memory_kaggle as original
from kaggle_pkg import memory_isolated_runner as isolated


ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "kaggle_pkg" / "push_memory_v9"


def build():
    if DEST.exists():
        raise FileExistsError(f"Refusing to overwrite {DEST}")
    prior = original.DEST
    try:
        original.DEST = DEST
        registration = original.build()
    finally:
        original.DEST = prior
    return write_isolated_package(registration)


def write_isolated_package(registration):
    notebook_path = DEST / "memory.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    notebook["cells"][0]["source"] = [
        "# E4B v9: task-isolated memory ablation\n",
        "Same v8 arms and synthetic wiring fixture; no leaderboard submission.\n",
        "Each task has a 2,000s process wall limit; the total evaluation has a separate 2,850s cap.\n",
        "Ungraded or unstarted tasks are reported separately, not silently counted as failed.\n",
    ]
    base = (ROOT / "kaggle_pkg" / "memory_runner.py").read_text(encoding="utf-8")
    extra = (ROOT / "kaggle_pkg" / "memory_isolated_runner.py").read_text(encoding="utf-8")
    import_line = (
        "from kaggle_pkg.memory_runner import SMOKE_SECONDS, TASK_LIMITS, "
        "WIRING_TASK_ID, audit_trace, audit_wiring\n"
    )
    if extra.count(import_line) != 1:
        raise ValueError("Isolated runner import changed")
    runner = base + "\n" + extra.replace(import_line, "", 1) + (
        "\nrun_experiment(WORK, AGENT_DIRS, TASKS, TASK_IDS, SNAPS, BASE_URLS, SERVERS,"
        " wiring_agent=WIRING_AGENT, wiring_tasks=WIRING_TASKS)\n"
    )
    ast.parse(runner)
    notebook["cells"][-1] = original.cell(runner, 5)
    notebook_path.write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    registration.update(
        notebook_sha256=hashlib.sha256(notebook_path.read_bytes()).hexdigest(),
        experiment_revision=9,
        task_wall_timeout_seconds=isolated.TASK_SECONDS,
        eval_seconds=isolated.EVALUATION_SECONDS,
        concurrency_per_gpu=isolated.CONCURRENCY,
        scheduler="one evaluator process per task, eight simultaneous tasks per GPU",
        timeouts="preserve persisted grades; missing grades are ungraded, not failures",
        notebook_limit_source="requires a platform launch limit; not enforced by the notebook",
        warning=(
            "The 2850s total cap can prevent all 208 tasks finishing; "
            "process-per-task resource use and real Kaggle throughput are unverified."
        ),
    )
    (DEST / "registration.json").write_text(json.dumps(registration, indent=2), encoding="utf-8")
    return registration


def refresh():
    registration = json.loads((DEST / "registration.json").read_text(encoding="utf-8"))
    notebook_hash = hashlib.sha256((DEST / "memory.ipynb").read_bytes()).hexdigest()
    if registration.get("experiment_revision") != 9 or notebook_hash != registration.get("notebook_sha256"):
        raise ValueError("Existing notebook does not match the V9 registration")
    return write_isolated_package(registration)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-generated", action="store_true")
    args = parser.parse_args()
    print(json.dumps(refresh() if args.refresh_generated else build(), indent=2))
