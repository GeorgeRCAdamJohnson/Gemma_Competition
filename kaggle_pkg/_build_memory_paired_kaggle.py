"""Freeze a 32-execution paired diagnostic using unchanged V9 policy bytes."""
import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile

from kaggle_pkg._build_memory_kaggle import cell
from kaggle_pkg.run_experiment import preflight


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "kaggle_pkg" / "push_memory_v10"
TASK_IDS = [
    "fastapi_14463", "rich_3454", "rich_3518", "rich_3882",
    "rich_4077", "fastapi_14458", "fastapi_9425", "rich_2725",
]


def build():
    if DEST.exists():
        raise FileExistsError(f"Refusing to overwrite {DEST}")
    prior = ROOT / "kaggle_pkg" / "push_memory_v9"
    metadata, registration = preflight(prior)
    notebook = json.loads((prior / metadata["code_file"]).read_text(encoding="utf-8"))
    stage = "".join(notebook["cells"][3]["source"])
    tree = ast.parse(stage)
    literals = [node.value.args[0].value for node in tree.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == "bundle" for target in node.targets)
                and isinstance(node.value, ast.Call) and len(node.value.args) == 1
                and isinstance(node.value.args[0], ast.Constant)
                and isinstance(node.value.args[0].value, str)]
    if len(literals) != 1:
        raise ValueError("Frozen V9 bundle declaration changed")
    old_literal = literals[0]
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(old_literal))) as archive:
        files = {}
        for member in archive.getmembers():
            if member.isfile():
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError(f"Unreadable bundle member: {member.name}")
                files[member.name] = source.read()
    tasks = [json.loads(line) for line in files["tasks.jsonl"].splitlines()]
    by_id = {task["instance_id"]: task for task in tasks}
    files["tasks.jsonl"] = "".join(json.dumps(by_id[task]) + "\n" for task in TASK_IDS).encode()
    files["ab_tasks.json"] = json.dumps(TASK_IDS).encode()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in sorted(files.items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    bundle = stream.getvalue()
    bundle_hash = hashlib.sha256(bundle).hexdigest()
    if stage.count(old_literal) != 1 or stage.count("== len(set(TASK_IDS)) == 26") != 1:
        raise ValueError("Frozen V9 stage changed")
    stage = stage.replace(old_literal, base64.b64encode(bundle).decode(), 1)
    stage = stage.replace(registration["bundle_sha256"], bundle_hash)
    stage = stage.replace("== len(set(TASK_IDS)) == 26", "== len(set(TASK_IDS)) == 8", 1)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][0]["source"] = [
        "# E4B V10: complete-pair memory diagnostic\n",
        "Eight forensic-selected development tasks, two rounds, both frozen V9 arms: 32 executions.\n",
        "All eight jobs/GPU start together; no arm barrier or second wave. No leaderboard submission.\n",
        "2000s task wall; 2850s evaluation cap; request a separate 3600s platform cap.\n",
    ]
    base = (ROOT / "kaggle_pkg" / "memory_runner.py").read_text(encoding="utf-8")
    isolated = (ROOT / "kaggle_pkg" / "memory_isolated_runner.py").read_text(encoding="utf-8")
    import_line = (
        "from kaggle_pkg.memory_runner import SMOKE_SECONDS, TASK_LIMITS, "
        "WIRING_TASK_ID, audit_trace, audit_wiring\n"
    )
    if isolated.count(import_line) != 1:
        raise ValueError("Isolated runner import changed")
    runner = base + "\n" + isolated.replace(import_line, "", 1) + (
        "\nrun_experiment(WORK, AGENT_DIRS, TASKS, TASK_IDS, SNAPS, BASE_URLS, SERVERS,"
        " wiring_agent=WIRING_AGENT, wiring_tasks=WIRING_TASKS,"
        " jobs_by_gpu=paired_plan(TASK_IDS), rounds=2, cohort='kaggle_memory_v10')\n"
    )
    notebook["cells"][-1] = cell(runner, 5)
    DEST.mkdir()
    (DEST / metadata["code_file"]).write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    (DEST / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    registration.update(
        notebook_sha256=hashlib.sha256((DEST / metadata["code_file"]).read_bytes()).hexdigest(),
        bundle_sha256=bundle_hash, tasks_sha256=hashlib.sha256(files["tasks.jsonl"]).hexdigest(),
        task_ids=TASK_IDS, rounds=2, experiment_revision=10,
        scheduler="32 immediate jobs: eight per GPU, both arms and both rounds mixed in each lane",
        selection="development-selected from V9 forensic; neither fresh holdout nor leaderboard forecast",
        warning="Small selected diagnostic; per-task startup/grading included in 2000s wall cap.",
        criteria={
            "all_task_round_pairs_graded": 16, "round_wins_at_least": 2,
            "extra_solves_at_least": 4, "first_recall_delivery_each_arm_at_least": 16,
            "control_nonempty_recalls": 0,
        },
    )
    (DEST / "registration.json").write_text(json.dumps(registration, indent=2), encoding="utf-8")
    preflight(DEST)
    return registration


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
