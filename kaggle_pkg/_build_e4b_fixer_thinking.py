"""Freeze a paired E4B fixer thinking-budget experiment from the Seed39 inputs."""
import argparse
import ast
import base64
import gzip
import io
import json
import tarfile

from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import (
    THINKING_CONTROL_BUDGET, THINKING_EVAL_SECONDS, THINKING_MAX_ROUNDS,
    THINKING_NOTEBOOK_SECONDS, THINKING_TASKS, thinking_plan,
)


SOURCE = ROOT / "kaggle_pkg" / "push_e4b_repair_decisions_seed39_r1_r5_v2"
PARENT_ARM = "G_startup_lora"
SAMPLING = "sub_agents/configs/sampling.yaml"
FIXER = "sub_agents/fixer.yaml"
FIXER_SAMPLING = "sub_agents/configs/fixer_sampling.yaml"
# Explicit allowlist of maintenance cases; do not dispatch the rest of Seed39.
MAINTENANCE_IDS = frozenset("""
fastapi_14851 fastapi_14873 fastapi_14794 fastapi_14492 fastapi_14463 fastapi_14458
fastapi_9753 fastapi_5077 fastapi_9555 fastapi_9425 fastapi_14077
rich_4070 rich_4077 rich_3718 rich_3894 rich_3905 rich_3777 rich_3518 rich_3521 rich_3506
""".split())


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old[:120]!r} in frozen input")
    return text.replace(old, new, 1)


def build(*, treatment_budget, rounds, output_root=ROOT / "Outputs"):
    control_arm, treatment_arm = plan = thinking_plan(rounds, treatment_budget)
    title = f"E4B Fixer Thinking {treatment_budget} R{rounds}"
    notebook_name = title.lower().replace(" ", "-")
    slug = f"comfyops/{notebook_name}"
    destination = output_root / f"{notebook_name}-package"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    metadata, parent = preflight(SOURCE)
    task_ids = [task for task in parent["task_ids"] if task in MAINTENANCE_IDS]
    if len(task_ids) != THINKING_TASKS or set(task_ids) != MAINTENANCE_IDS:
        raise ValueError("Frozen cohort no longer includes the exact maintenance allowlist")
    rows = {}
    for line in (ROOT / "kaggle_pkg" / "taskdefs" / "tasks.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        task = row["instance_id"]
        if task in parent["task_ids"]:
            if task in rows:
                raise ValueError(f"Duplicate task definition: {task}")
            rows[task] = (json.dumps(row) + "\n").encode()
    if digest(b"".join(rows[task] for task in parent["task_ids"])) != parent["tasks_sha256"]:
        raise ValueError("Local task definitions differ from the frozen mounted Seed39 manifest")
    tasks_hash = digest(b"".join(rows[task] for task in task_ids))

    notebook = json.loads((SOURCE / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    encoded = next(
        ast.literal_eval(node.value.args[0])
        for node in ast.parse(stage).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "bundle" for target in node.targets)
    )
    run_path = "support/kaggle_pkg/tool_lora_runner.py"
    prefix = f"arms/{PARENT_ARM}/"
    files = {}
    control = {}
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as original:
        for member in original.getmembers():
            contents = original.extractfile(member).read()
            if member.name.startswith(prefix):
                control[member.name.removeprefix(prefix)] = contents
            else:
                files[member.name] = contents
    files["ab_tasks.json"] = json.dumps(task_ids).encode()
    files[run_path] = (ROOT / "kaggle_pkg" / "tool_lora_runner.py").read_bytes()
    treatment = {
        **control,
        FIXER: replace_once(control[FIXER], b"!include configs/sampling.yaml",
                            b"!include configs/fixer_sampling.yaml"),
        FIXER_SAMPLING: replace_once(control[SAMPLING],
                                     f"thinking_budget: {THINKING_CONTROL_BUDGET}\n".encode(),
                                     f"thinking_budget: {treatment_budget}\n".encode()),
    }
    policies = {control_arm: control, treatment_arm: treatment}
    hashes = {}
    for arm, policy in policies.items():
        hashes[arm] = {name: digest(raw) for name, raw in policy.items()}
        files.update({f"arms/{arm}/{name}": raw for name, raw in policy.items()})
    if hashes[control_arm] != parent["treatment_file_hashes"]:
        raise ValueError("Control policy differs from the frozen repair-decisions policy")

    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, contents in sorted(files.items()):
            member = tarfile.TarInfo(name)
            member.size = len(contents)
            archive.addfile(member, io.BytesIO(contents))
    bundle = gzip.compress(stream.getvalue(), mtime=0)
    bundle_hash = digest(bundle)
    if stage.count(parent["bundle_sha256"]) != 2:
        raise ValueError("Unexpected frozen bundle hash layout")
    stage = replace_once(stage, encoded, base64.b64encode(bundle).decode()).replace(
        parent["bundle_sha256"], bundle_hash)
    for old, new in (
        ("== 39", f"== {THINKING_TASKS}"),
        (parent["tasks_sha256"], tasks_hash),
        (f'AGENT = WORK / "arms" / "{PARENT_ARM}"',
         f'AGENT = WORK / "arms" / "{control_arm}"\nTREATMENT = WORK / "arms" / "{treatment_arm}"'),
        ('ADAPTERS = discover_adapters(str(AGENT), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)',
         'shutil.copytree(AGENT / "adapters", TREATMENT / "adapters")\n'
         'ADAPTERS = discover_adapters(str(AGENT), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)'),
        ("G_startup; fixer adapter only; verifier unchanged",
         f"G_startup; fixer thinking {THINKING_CONTROL_BUDGET} vs {treatment_budget}; "
         "same fixer adapter and unchanged verifier"),
    ):
        stage = replace_once(stage, old, new)
    runtime = "".join(notebook["cells"][2]["source"])
    notebook["cells"][2] = cell(
        runtime + '\nif (adk_submission.__version__, swegemma.__version__) != ("0.2.13", "0.2.11"):\n'
        '    raise RuntimeError("Registered ADK submission/evaluator versions were not mounted")\n', 2)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][4] = cell(
        "from kaggle_pkg.tool_lora_runner import run\n"
        "run(WORK, TREATMENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,\n"
        f"    control_agent=AGENT, rounds={rounds}, thinking_budget={treatment_budget})\n", 4)
    notebook["cells"][0]["source"] = [
        "# E4B paired fixer thinking budgets\n",
        f"{THINKING_TASKS} maintenance cases, {rounds} matched rounds, two arms on the same GPU per pair.\n",
        "Only the fixer thinking budget changes; no leaderboard submission.\n",
        "Frozen notebook: rebuild with --rounds and --fixer-budget instead of editing cells.\n",
    ]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    metadata.update(id=slug, title=title, code_file=f"{notebook_name}.ipynb")
    round_labels = list(range(1, rounds + 1))
    expected_pairs = THINKING_TASKS * rounds
    registration = dict(
        parent, slug=slug, notebook_sha256=digest(raw_notebook), bundle_sha256=bundle_hash,
        tasks_sha256=tasks_hash, task_ids=task_ids, parent_slug=parent["slug"], parent_version=2,
        parent_notebook_sha256=parent["notebook_sha256"],
        rounds=rounds, round_labels=round_labels, fixer_thinking_budgets=plan,
        notebook_seconds=THINKING_NOTEBOOK_SECONDS, eval_seconds=THINKING_EVAL_SECONDS,
        baseline_file_hashes=hashes[control_arm], treatment_file_hashes=hashes[treatment_arm],
        arm_hashes={arm: digest(json.dumps(value, sort_keys=True).encode())
                    for arm, value in hashes.items()},
        comparison=f"Contemporaneous, same-lane matched task/round pairs: fixer budget "
                   f"{THINKING_CONTROL_BUDGET} vs {treatment_budget}. "
                   "Both fixers use repair-decisions v1. The base verifier stays at 4096, output cap "
                   "at 5000; prompt, model, tools, verifier and limits are fixed.",
        criteria={
            **parent["criteria"],
            "expected_tasks": THINKING_TASKS,
            "expected_pairs": expected_pairs,
            "expected_executions": expected_pairs * len(plan),
            "round_labels": round_labels,
            "positive_screen": f"Require {expected_pairs} attempted pairs, no global deadline or "
                               f"routing violations, at least {rounds} additional verified solves for "
                               f"{treatment_arm}, task-cluster sign "
                               "flip p <= 0.05, and a positive delta in clean paired grades.",
            "report": "Verified solves, per-round and per-repo outcomes, clean discordances, ungraded, "
                      "timeouts, overflows, and collection errors. Partial results are descriptive. "
                      "Abort on input/serving gates; no automatic retry or leaderboard claim.",
        },
        resources=f"Private internet-off, four L4s, 32K context, 8 slots per lane; "
                  f"{THINKING_NOTEBOOK_SECONDS}s notebook cap "
                  f"({4 * THINKING_NOTEBOOK_SECONDS / 3600:g} device-hours), "
                  f"{THINKING_EVAL_SECONDS}s eval cap, 2,000s task wall; no Drive or submission.",
    )
    del registration["historical_cohort"]
    registration["source_task_manifest_sha256"] = parent["tasks_sha256"]
    destination.mkdir()
    (destination / metadata["code_file"]).write_bytes(raw_notebook)
    for name, value in (("kernel-metadata.json", metadata), ("registration.json", registration)):
        (destination / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    preflight(destination, for_launch=True)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, choices=range(1, THINKING_MAX_ROUNDS + 1), required=True)
    parser.add_argument("--fixer-budget", type=int, metavar="TOKENS", required=True,
                        help=f"Treatment budget, 0-{THINKING_CONTROL_BUDGET - 1}")
    args = parser.parse_args()
    if not 0 <= args.fixer_budget < THINKING_CONTROL_BUDGET:
        parser.error(f"--fixer-budget must be 0-{THINKING_CONTROL_BUDGET - 1}")
    print(build(treatment_budget=args.fixer_budget, rounds=args.rounds))
