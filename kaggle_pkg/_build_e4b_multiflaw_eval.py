"""Multi-flaw v1 adapter evaluation: the swing-repeat harness with the fixer adapter swapped.

Spec: train/MULTIFLAW_LORA_SPEC.md section 6. Identical to kaggle_pkg/_build_e4b_swing_repeats.py (baseline
comfyops/e4b-swing-task-repeats-r100: the repair-decisions v1 policy of submission 58547656, 17 swing tasks x 100)
except:
- the adapter files come from the Kaggle dataset --dataset, served under the same name `repair_decisions_v1` so the
  agent YAML (fixer routing) is byte-identical to the baseline;
- vLLM serves at the adapter's rank (tool_lora_runner reads it from adapter_config.json).
Paired by task against the 100-attempt baseline. No leaderboard submission.

usage: python -m kaggle_pkg._build_e4b_multiflaw_eval --rounds 50 --adapter-dir Outputs/e4b-multiflaw-v1-20261125/adapter
"""
import argparse
import ast
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile

from kaggle_pkg._build_e4b_slots_check import PARENT_ARM, RUN_PATH, SOURCE, replace_once
from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import (
    SWING_EVAL_SECONDS, SWING_MAX_ROUNDS, SWING_NOTEBOOK_SECONDS, SWING_SLOTS, SWING_TASKS,
)

OLD_DATASET = "e4b-repair-decisions-v1-pilot"
OLD_MODEL_SHA = "9f6b42913234eb5b9ff27a9c686bb68348c29403ca0ba9c761c8d6538827cc85"
OLD_CONFIG_SHA = "a0d3ea9560655956305345562eeb7985a49f3622eff8e3539bf665343baa53cf"
BASELINE = "comfyops/e4b-swing-task-repeats-r100"


def build(*, rounds, adapter_dir, dataset, tag="V1", output_root=ROOT / "Outputs"):
    adapter_dir = Path(adapter_dir)
    model_sha = hashlib.sha256((adapter_dir / "adapter_model.safetensors").read_bytes()).hexdigest()
    config_sha = hashlib.sha256((adapter_dir / "adapter_config.json").read_bytes()).hexdigest()
    rank = json.loads((adapter_dir / "adapter_config.json").read_text())["r"]
    dataset_name = dataset.split("/")[1]
    title = f"E4B Multiflaw {tag} Eval R{rounds}"
    notebook_name = title.lower().replace(" ", "-")
    slug = f"comfyops/{notebook_name}"
    destination = output_root / f"{notebook_name}-package"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    metadata, parent = preflight(SOURCE)
    task_ids = list(parent["task_ids"])
    if len(task_ids) != 39 or len(set(task_ids)) != 39 or not set(SWING_TASKS) <= set(task_ids):
        raise ValueError("Frozen Seed39 cohort changed or lacks a swing task")
    swing = [task for task in task_ids if task in SWING_TASKS]

    notebook = json.loads((SOURCE / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    encoded = next(
        ast.literal_eval(node.value.args[0])
        for node in ast.parse(stage).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "bundle" for target in node.targets)
    )
    files = {}
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as original:
        for member in original.getmembers():
            files[member.name] = original.extractfile(member).read()
    if RUN_PATH not in files:
        raise ValueError("Frozen bundle has no runner to replace")
    files[RUN_PATH] = (ROOT / "kaggle_pkg" / "tool_lora_runner.py").read_bytes()
    prefix = f"arms/{PARENT_ARM}/"
    policy = {name.removeprefix(prefix): raw for name, raw in files.items() if name.startswith(prefix)}
    policy_hashes = {name: digest(raw) for name, raw in sorted(policy.items())}
    if policy_hashes != parent["treatment_file_hashes"]:
        raise ValueError("Policy differs from the frozen repair-decisions policy")
    arm_hash = digest(json.dumps(policy_hashes, sort_keys=True).encode())
    if arm_hash != parent["arm_hashes"][PARENT_ARM]:
        raise ValueError("Arm hash differs from the frozen registration")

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
    # Swap the adapter source: dataset folder name and the two file hashes.
    stage = replace_once(stage, f'p.parent.name == "{OLD_DATASET}"', f'p.parent.name == "{dataset_name}"')
    if stage.count(OLD_MODEL_SHA) != 3:  # check, receipt, REGISTERED_INPUTS_OK line
        raise ValueError("Unexpected adapter hash layout in frozen input")
    stage = stage.replace(OLD_MODEL_SHA, model_sha)
    stage = replace_once(stage, OLD_CONFIG_SHA, config_sha)
    stage = replace_once(stage, "G_startup; fixer adapter only; verifier unchanged",
                         f"G_startup; multiflaw v1 adapter; 17 swing tasks x {rounds}; {SWING_SLOTS} slots per lane")
    runtime = "".join(notebook["cells"][2]["source"])
    notebook["cells"][2] = cell(
        runtime + '\nif (adk_submission.__version__, swegemma.__version__) != ("0.2.13", "0.2.11"):\n'
        '    raise RuntimeError("Registered ADK submission/evaluator versions were not mounted")\n', 2)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][4] = cell(
        "from kaggle_pkg.tool_lora_runner import run\n"
        "run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,\n"
        f"    rounds={rounds}, swing_repeat=True)\n", 4)
    notebook["cells"][0]["source"] = [
        "# E4B multi-flaw v1 adapter evaluation\n",
        f"Swing-repeat harness (baseline {BASELINE}) with the fixer adapter swapped for the multi-flaw v1 adapter "
        f"(rank {rank}). 17 swing tasks x {rounds} attempts, {SWING_SLOTS} slots on each of four L4 lanes. "
        "No leaderboard submission.\n",
    ]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    sources = [s for s in metadata["dataset_sources"] if not s.endswith("/" + OLD_DATASET)]
    if len(sources) != len(metadata["dataset_sources"]) - 1:
        raise ValueError("Baseline adapter dataset not found in kernel sources")
    metadata.update(id=slug, title=title, code_file=f"{notebook_name}.ipynb", dataset_sources=[*sources, dataset])
    executions = len(swing) * rounds
    registration = dict(
        parent, slug=slug, notebook_sha256=digest(raw_notebook), bundle_sha256=bundle_hash,
        task_ids=task_ids, swing_task_ids=swing, parent_slug=parent["slug"], parent_version=2,
        parent_notebook_sha256=parent["notebook_sha256"], rounds=rounds,
        round_labels=list(range(1, rounds + 1)), slots_per_lane=SWING_SLOTS,
        concurrency_per_gpu={f"gpu{g}": SWING_SLOTS for g in range(4)},
        notebook_seconds=SWING_NOTEBOOK_SECONDS, eval_seconds=SWING_EVAL_SECONDS,
        baseline_file_hashes=policy_hashes, treatment_file_hashes=policy_hashes,
        arm_hashes={PARENT_ARM: arm_hash},
        adapter_dataset=dataset, adapter_model_sha256=model_sha, adapter_config_sha256=config_sha,
        adapter_rank=rank, baseline_slug=BASELINE,
        comparison=f"Multi-flaw v1 adapter (train/MULTIFLAW_LORA_SPEC.md) in place of repair-decisions v1 on the fixer; "
                   f"everything else identical to {BASELINE}. 17 swing tasks x {rounds} attempts vs that run's 100.",
        criteria={
            **parent["criteria"],
            "expected_tasks": len(swing), "expected_executions": executions,
            "round_labels": list(range(1, rounds + 1)),
            "complete_rule": f"Usable if >= 90% of {executions} executions start and >= 95% of started attempts are "
                             "real-graded; otherwise report as partial and use complete rounds only.",
            "analysis": "Primary: pooled verified solve rate vs the baseline's 594/1700 (34.9%), task-stratified "
                        "(per-task difference weighted equally across the 17 tasks; Wilson intervals per task). "
                        "Secondary: overflow rate, mean attempt seconds (ratio vs baseline), gold-file-edit to solve "
                        "conversion, recurring wrong fix per task.",
            "pass_rule": "PASS if the task-stratified solve-rate gain is >= +4.0 points with t >= 2, the overflow "
                         "rate is not higher than baseline by more than 2 points, and mean attempt time ratio <= 1.10. "
                         "Otherwise the adapter is not submitted.",
            "report": "Per-task attempts, solves, interval vs baseline, overflows, grading coverage; lane-hours. "
                      "Abort on serving gates; no automatic retry or leaderboard claim.",
        },
        resources=f"Private internet-off, four L4s, 32K context, {SWING_SLOTS} slots per lane; "
                  f"{SWING_NOTEBOOK_SECONDS}s notebook cap, {SWING_EVAL_SECONDS}s evaluation, 2,000s task wall; "
                  "no Drive, training or submission.",
    )
    destination.mkdir()
    (destination / metadata["code_file"]).write_bytes(raw_notebook)
    for name, value in (("kernel-metadata.json", metadata), ("registration.json", registration)):
        (destination / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    preflight(destination, for_launch=True)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, choices=range(1, SWING_MAX_ROUNDS + 1), required=True)
    parser.add_argument("--adapter-dir", required=True)
    parser.add_argument("--dataset", default="comfyops/e4b-multiflaw-v1")
    parser.add_argument("--tag", default="V1", help="Title/slug tag, e.g. V1-Ep7 (slug: e4b-multiflaw-v1-ep7-eval-rN)")
    a = parser.parse_args()
    print(build(rounds=a.rounds, adapter_dir=a.adapter_dir, dataset=a.dataset, tag=a.tag))
