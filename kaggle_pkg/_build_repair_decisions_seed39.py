"""Freeze a five-round Seed39 diagnostic for the repair-decisions v1 adapter."""
import ast
import base64
import gzip
import io
import json
import tarfile

from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import (
    REPAIR_DECISIONS_ADAPTER, REPAIR_DECISIONS_NOTEBOOK_SECONDS,
    REPAIR_DECISIONS_ROUNDS, REPAIR_DECISIONS_SECONDS,
)


SOURCE = ROOT / "Outputs" / "kaggle_e4b_evidence_seed39"
DEST = ROOT / "kaggle_pkg" / "push_e4b_repair_decisions_seed39_r1_r5"
TITLE = "E4B repair decisions Seed39 rounds 1 to 5"
SLUG = "comfyops/e4b-repair-decisions-seed39-rounds-1-to-5"
OLD_DATASET = "comfyops/e4b-evidence-to-edit-seed-pilot"
ADAPTER_DATASET = "comfyops/e4b-repair-decisions-v1-pilot"
ADAPTER_SHA = "9f6b42913234eb5b9ff27a9c686bb68348c29403ca0ba9c761c8d6538827cc85"
CONFIG_SHA = "a0d3ea9560655956305345562eeb7985a49f3622eff8e3539bf665343baa53cf"
OLD_ADAPTER = "evidence_to_edit_seed"
TASKS_IN_FIXER = "sub_agents/fixer.yaml"
RUNNER_IN_BUNDLE = "support/kaggle_pkg/tool_lora_runner.py"


def build(destination=DEST, *, first_round=1):
    if first_round not in (1, 6):
        raise ValueError("Repair-decisions batches start at round 1 or 6")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    adapter_upload = ROOT / "kaggle_pkg" / "upload_e4b_repair_decisions_v1_pilot"
    if (digest((adapter_upload / "adapter_model.safetensors").read_bytes()) != ADAPTER_SHA
            or digest((adapter_upload / "adapter_config.json").read_bytes()) != CONFIG_SHA):
        raise ValueError("Pinned adapter/config hashes differ from the verified upload")
    metadata, parent = preflight(SOURCE / "package")
    receipt = json.loads((SOURCE / "receipt.json").read_bytes())
    report = json.loads((SOURCE / "result_report.json").read_bytes())
    if (receipt["version"] != 1 or report["version"] != 1
            or report["platform_status"] != "COMPLETE"
            or receipt["notebook_sha256"] != parent["notebook_sha256"]
            or report["experiment_summary"]["recorded"] != len(parent["task_ids"])
            or report["experiment_summary"]["routing_violations"]):
        raise ValueError("Require the original completed, routed Seed39 v1")
    if (len(parent["task_ids"]) != 39 or len(set(parent["task_ids"])) != 39
            or parent["task_content"] != "mounted"):
        raise ValueError("Require the frozen 39-task mounted Seed39 cohort")

    notebook = json.loads((SOURCE / "package" / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    tree = ast.parse(stage)
    encoded = next(ast.literal_eval(node.value.args[0]) for node in tree.body
                   if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == "bundle"
                           for target in node.targets))
    payload = base64.b64decode(encoded, validate=True)
    if digest(payload) != parent["bundle_sha256"]:
        raise ValueError("Stage bundle differs from the completed Seed39 registration")

    runner = (ROOT / "kaggle_pkg" / "tool_lora_runner.py").read_bytes()
    files = {}
    stream = io.BytesIO()
    with (tarfile.open(fileobj=io.BytesIO(payload)) as original,
          tarfile.open(fileobj=stream, mode="w") as updated):
        for member in original.getmembers():
            if not member.isfile():
                continue
            source = original.extractfile(member)
            if source is None:
                raise ValueError(f"Unreadable bundle member: {member.name}")
            contents = runner if member.name == RUNNER_IN_BUNDLE else source.read()
            if member.name == f"arms/G_startup_lora/{TASKS_IN_FIXER}":
                old = f"adapter: {OLD_ADAPTER}\n".encode()
                if contents.count(old) != 1:
                    raise ValueError("Expected exactly one old fixer adapter declaration")
                contents = contents.replace(
                    old, f"adapter: {REPAIR_DECISIONS_ADAPTER}\n".encode(), 1)
            if member.name.startswith("arms/G_startup_lora/"):
                files[member.name.removeprefix("arms/G_startup_lora/")] = contents
            info = tarfile.TarInfo(member.name)
            info.size = len(contents)
            updated.addfile(info, io.BytesIO(contents))
    if TASKS_IN_FIXER not in files:
        raise ValueError("Treatment fixer policy is missing from the frozen bundle")
    bundle = gzip.compress(stream.getvalue(), mtime=0)

    replacements = (
        (encoded, base64.b64encode(bundle).decode(), 1),
        (parent["bundle_sha256"], digest(bundle), 2),
        (parent["adapter_sha256"], ADAPTER_SHA, 3),
        (parent["adapter_config_sha256"], CONFIG_SHA, 1),
        (OLD_DATASET.split("/")[-1], ADAPTER_DATASET.split("/")[-1], 1),
    )
    for old, new, count in replacements:
        if stage.count(old) != count:
            raise ValueError(f"Expected {count} stage occurrence(s) of {old!r}")
        stage = stage.replace(old, new, count)
    stage = stage.replace(OLD_ADAPTER, REPAIR_DECISIONS_ADAPTER)
    if OLD_ADAPTER in stage:
        raise ValueError("Old adapter name remains in the notebook stage")

    last_round = first_round + REPAIR_DECISIONS_ROUNDS - 1
    title = TITLE if first_round == 1 else "E4B repair decisions Seed39 rounds 6 to 10"
    slug = SLUG if first_round == 1 else "comfyops/e4b-repair-decisions-seed39-rounds-6-to-10"
    notebook["cells"][0]["source"] = [
        "# E4B at 32K: repair-decisions v1 on Seed39\n",
        f"Adapter-only rounds {first_round}-{last_round} on the frozen 39-task cohort (195 attempts).\n",
        "G_startup policy; LoRA on the fixer only; verifier remains base.\n",
        "Four L4 lanes, eight slots per lane; no paired base arm or leaderboard submission.\n",
    ]
    notebook["cells"][3] = cell(stage, 3)
    invocation = "".join(notebook["cells"][4]["source"])
    if invocation.count("evidence_seed=True)") != 1:
        raise ValueError("Original Seed39 runner invocation no longer matches")
    notebook["cells"][4] = cell(invocation.replace(
        "evidence_seed=True)",
        f"rounds={REPAIR_DECISIONS_ROUNDS}, repair_decisions=True, "
        f"repair_first_round={first_round})"), 4)
    raw_notebook = json.dumps(notebook, indent=1).encode()

    task_hashes = dict(parent["baseline_file_hashes"])
    task_hashes[TASKS_IN_FIXER] = digest(files[TASKS_IN_FIXER])
    registration = dict(parent)
    registration.update(
        parent_slug=parent["slug"],
        parent_version=1,
        parent_notebook_sha256=parent["notebook_sha256"],
        slug=slug,
        notebook_sha256=digest(raw_notebook),
        bundle_sha256=digest(bundle),
        adapter_sha256=ADAPTER_SHA,
        adapter_config_sha256=CONFIG_SHA,
        adapter_dataset=ADAPTER_DATASET,
        treatment_file_hashes=task_hashes,
        arm_hashes={"G_startup_lora": digest(json.dumps(task_hashes, sort_keys=True).encode())},
        rounds=REPAIR_DECISIONS_ROUNDS,
        round_labels=list(range(first_round, last_round + 1)),
        notebook_seconds=REPAIR_DECISIONS_NOTEBOOK_SECONDS,
        eval_seconds=REPAIR_DECISIONS_SECONDS,
        criteria={
            **parent["criteria"],
            "expected_tasks": 39,
            "expected_executions": REPAIR_DECISIONS_ROUNDS * len(parent["task_ids"]),
            "round_labels": list(range(first_round, last_round + 1)),
            "report": "Per-round verified solves, valid grades, incomplete coverage, "
                      "routing violations, overflows, timeouts and other errors. "
                      "No auto-resubmit or leaderboard claim.",
        },
        comparison="Five adapter-only rounds on the exact frozen Seed39 cohort at 32K. "
                   "The repair-decisions v1 adapter is on the fixer only and the verifier remains base; "
                   "historical comparisons are descriptive, not a contemporaneous paired A/B.",
        resources="Single private internet-off four-L4 job, 10,800s wall (12 device-hours maximum), "
                  "9,600s evaluation, 2,000s task wall; no Drive, training or leaderboard submission.",
    )
    if (registration["adapter_sha256"] != ADAPTER_SHA
            or registration["adapter_config_sha256"] != CONFIG_SHA
            or registration["adapter_dataset"] != ADAPTER_DATASET):
        raise ValueError("New adapter identity was not fully registered")

    old_dataset_name = OLD_DATASET
    dataset_sources = metadata["dataset_sources"]
    if dataset_sources.count(old_dataset_name) != 1:
        raise ValueError("Expected one mounted old adapter dataset in kernel metadata")
    if first_round == 6:
        _, preceding = preflight(ROOT / "Outputs" / "kaggle_e4b_repair_decisions_seed39_r1_r5_v2" / "package")
        for key in ("tasks_sha256", "task_ids", "baseline_file_hashes", "treatment_file_hashes",
                    "adapter_sha256", "adapter_config_sha256", "adapter_dataset",
                    "task_limits", "task_wall_timeout_seconds", "concurrency_per_gpu",
                    "max_model_len", "notebook_seconds", "eval_seconds"):
            if registration[key] != preceding[key]:
                raise ValueError(f"Rounds 6-10 differ from the frozen prior batch: {key}")
        registration["preceding_batch"] = {
            "slug": preceding["slug"], "version": 2,
            "notebook_sha256": preceding["notebook_sha256"],
        }
    metadata.update(
        id=slug,
        title=title,
        code_file=f"e4b-repair-decisions-seed39-r{first_round}-r{last_round}.ipynb",
        dataset_sources=[
            ADAPTER_DATASET if name == old_dataset_name else name
            for name in dataset_sources
        ],
    )
    destination.mkdir()
    (destination / metadata["code_file"]).write_bytes(raw_notebook)
    (destination / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2) + "\n",
                                                      encoding="utf-8")
    (destination / "registration.json").write_text(json.dumps(registration, indent=2) + "\n",
                                                   encoding="utf-8")
    preflight(destination)
    return destination


if __name__ == "__main__":
    print(build())
