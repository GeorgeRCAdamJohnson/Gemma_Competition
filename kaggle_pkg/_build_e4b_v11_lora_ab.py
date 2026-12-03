"""Paired E4B A/B on the v1.1 pack: v1 rule + gate v1.1 WITH the fixer LoRA (rule arm) vs WITHOUT it (control arm).

control = repair-decisions v1 + SEARCH RULE (= the submitted pack; fixer.md bc683f908632, check.py fe272eab6e6f)
treat   = control with skills/submit-gate/scripts/check.py replaced by gate v1.1 (Outputs/gate_v2/check_v11.py):
          when pytest does not complete on the ORIGINAL code, keep only test files that run on the original code;
          none left -> ACCEPTED (no comparable test). Only check.py differs.
Tasks: those where v1's 'cannot compare' reject fires in the recorded v1-rule attempts or rejects gold in the replay.
12 slots per L4 lane, /tmp workspaces, both arms keep the repair_decisions_v1 adapter.

Only sub_agents/fixer.yaml differs (control drops the `adapter: repair_decisions_v1` line; the adapter stays served).
All 39 Seed39 tasks. Two identical kernels (--tag a / b) run in parallel; merge with b rounds relabelled 11-20.

usage: python -m kaggle_pkg._build_e4b_v11_lora_ab --rounds 10 --tag a
"""
import argparse
import ast
import base64
import gzip
import hashlib
import io
import json
import tarfile

from kaggle_pkg._build_e4b_search_rule_ab import CONTROL_ARM, ISOLATED_PATH, RULE, STEP1
from kaggle_pkg._build_e4b_slots_check import PARENT_ARM, RUN_PATH, SOURCE, replace_once
from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import SWING_MAX_ROUNDS, SWING_NOTEBOOK_SECONDS, SWING_SLOTS

ADAPTER_LINE = "adapter: repair_decisions_v1\n"
GATE = "skills/submit-gate/scripts/check.py"


def build(*, rounds, tag, adapter_dir=None, dataset=None, name=None, guard=False, output_root=ROOT / "Outputs"):
    title = f"E4B V11 {name} AB R{rounds} {tag}" if name else f"E4B V11 Lora AB R{rounds} {tag}"
    notebook_name = title.lower().replace(" ", "-")
    slug = f"comfyops/{notebook_name}"
    destination = output_root / f"{notebook_name}-package"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    metadata, parent = preflight(SOURCE)
    task_ids = list(parent["task_ids"])
    TASKS = list(task_ids)
    assert len(TASKS) == 39
    notebook = json.loads((SOURCE / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    encoded = next(
        ast.literal_eval(node.value.args[0]) for node in ast.parse(stage).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "bundle" for target in node.targets))
    files = {}
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as original:
        for member in original.getmembers():
            files[member.name] = original.extractfile(member).read()
    files[RUN_PATH] = (ROOT / "kaggle_pkg" / "tool_lora_runner.py").read_bytes()
    files[ISOLATED_PATH] = (ROOT / "kaggle_pkg" / "memory_isolated_runner.py").read_bytes()
    prefix = f"arms/{PARENT_ARM}/"
    frozen = {n.removeprefix(prefix): v for n, v in files.items() if n.startswith(prefix)}
    if {n: digest(v) for n, v in sorted(frozen.items())} != parent["treatment_file_hashes"]:
        raise ValueError("Policy differs from the frozen repair-decisions policy")
    md = frozen["sub_agents/prompts/fixer.md"].decode("utf-8")
    assert md.count(STEP1) == 1
    rule_md = md.replace(STEP1, STEP1 + "\n" + RULE, 1).encode("utf-8")
    assert hashlib.sha256(rule_md).hexdigest().startswith("bc683f908632")
    v11 = (ROOT / "Outputs" / "gate_v2" / "check_v11.py").read_bytes()
    assert hashlib.sha256(frozen[GATE]).hexdigest().startswith("fe272eab6e6f")
    assert hashlib.sha256(v11).hexdigest().startswith("5530ecde820f")
    fy = frozen["sub_agents/fixer.yaml"].decode("utf-8")
    assert fy.count(ADAPTER_LINE) == 1
    for name, raw in frozen.items():
        files[f"arms/{CONTROL_ARM}/{name}"] = raw
    for arm_prefix in (f"arms/{CONTROL_ARM}/", prefix):
        files[f"{arm_prefix}sub_agents/prompts/fixer.md"] = rule_md
        files[f"{arm_prefix}{GATE}"] = v11
    files[f"arms/{CONTROL_ARM}/sub_agents/fixer.yaml"] = fy.replace(ADAPTER_LINE, "", 1).encode("utf-8")
    control_hashes = {n.removeprefix(f"arms/{CONTROL_ARM}/"): digest(v) for n, v in sorted(files.items())
                      if n.startswith(f"arms/{CONTROL_ARM}/")}
    treat_hashes = {n.removeprefix(prefix): digest(v) for n, v in sorted(files.items()) if n.startswith(prefix)}
    changed = sorted(n for n in treat_hashes if treat_hashes[n] != control_hashes.get(n))
    if changed != ["sub_agents/fixer.yaml"]:
        raise ValueError(f"Unexpected treatment diff: {changed}")
    sub_reg = json.loads((ROOT / "kaggle_pkg" / "push_submit_e4b_rule" / "registration.json").read_text())
    want = dict(sub_reg["policy_hashes"], **{GATE: digest(v11)})
    if {k: treat_hashes[k] for k in want} != want:
        raise ValueError("Rule arm is not the submitted v1 rule pack + gate v1.1")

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
    stage = replace_once(stage, encoded, base64.b64encode(bundle).decode()).replace(parent["bundle_sha256"], bundle_hash)
    swap = None
    if adapter_dir:
        from pathlib import Path as _P
        ad = _P(adapter_dir)
        msha = hashlib.sha256((ad / "adapter_model.safetensors").read_bytes()).hexdigest()
        csha = hashlib.sha256((ad / "adapter_config.json").read_bytes()).hexdigest()
        OLD_DS, OLD_M, OLD_C = ("e4b-repair-decisions-v1-pilot",
                                "9f6b42913234eb5b9ff27a9c686bb68348c29403ca0ba9c761c8d6538827cc85",
                                "a0d3ea9560655956305345562eeb7985a49f3622eff8e3539bf665343baa53cf")
        stage = replace_once(stage, f'p.parent.name == "{OLD_DS}"', f'p.parent.name == "{dataset.split("/")[1]}"')
        if stage.count(OLD_M) != 3:
            raise ValueError("Unexpected adapter hash layout in frozen input")
        stage = stage.replace(OLD_M, msha)
        stage = replace_once(stage, OLD_C, csha)
        metadata["dataset_sources"] = [d for d in metadata["dataset_sources"] if not d.endswith(OLD_DS)] + [dataset]
        swap = dict(adapter_dir=str(ad), dataset=dataset, adapter_sha256=msha, adapter_config_sha256=csha, name=name)
    anchor = "ADAPTERS = discover_adapters(str(AGENT), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)\n"
    stage = replace_once(stage, anchor, anchor + (
        f'CONTROL = WORK / "arms" / "{CONTROL_ARM}"\n'
        'shutil.copytree(destination, CONTROL / "adapters" / "repair_decisions_v1")\n'
        'assert set(discover_adapters(str(CONTROL), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS).adapters) == '
        '{"repair_decisions_v1"}\n'))
    stage = replace_once(stage, "G_startup; fixer adapter only; verifier unchanged",
                         f"v1.1 LoRA A/B {tag}; v1.1 no-LoRA vs v1.1 + LoRA; {len(TASKS)} x {rounds} x 2; {SWING_SLOTS} slots; /tmp")
    runtime = "".join(notebook["cells"][2]["source"])
    notebook["cells"][2] = cell(
        runtime + '\nif (adk_submission.__version__, swegemma.__version__) != ("0.2.13", "0.2.11"):\n'
        '    raise RuntimeError("Registered ADK submission/evaluator versions were not mounted")\n', 2)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][4] = cell(
        "from kaggle_pkg.tool_lora_runner import run\n"
        "run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,\n"
        f"    rounds={rounds}, prompt_compare=True, control_agent=CONTROL, control_no_lora=True"
        f"{', adapter_guard=True' if guard else ''})\n", 4)
    notebook["cells"][0]["source"] = [
        f"# E4B v1.1 LoRA A/B ({tag})\n",
        f"v1.1 pack without vs with the fixer LoRA; {len(TASKS)} tasks x {rounds} x 2; /tmp workspaces.\n"]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    metadata.update(id=slug, title=title, code_file=f"{notebook_name}.ipynb")
    registration = dict(
        parent, slug=slug, notebook_sha256=digest(raw_notebook), bundle_sha256=bundle_hash, task_ids=task_ids,
        run_task_ids=TASKS, parent_slug=parent["slug"], parent_version=2, parent_notebook_sha256=parent["notebook_sha256"],
        rounds=rounds, round_labels=list(range(1, rounds + 1)), slots_per_lane=SWING_SLOTS,
        concurrency_per_gpu={f"gpu{g}": SWING_SLOTS for g in range(4)}, notebook_seconds=SWING_NOTEBOOK_SECONDS,
        baseline_file_hashes=control_hashes, treatment_file_hashes=treat_hashes,
        arm_hashes={CONTROL_ARM: digest(json.dumps(control_hashes, sort_keys=True).encode()),
                    PARENT_ARM: digest(json.dumps(treat_hashes, sort_keys=True).encode())},
        search_rule_text=RULE, sandbox_root="/tmp", adapter_swap=swap,
        comparison="Paired: control = v1 rule pack + gate v1.1, fixer on the base model; rule = same + fixer LoRA "
                   "repair_decisions_v1. Only sub_agents/fixer.yaml differs.", replicate_tag=tag,
        criteria={**parent["criteria"], "expected_tasks": len(TASKS), "expected_executions": len(TASKS) * 2 * rounds,
                  "round_labels": list(range(1, rounds + 1))},
        resources=f"Private internet-off, four L4s, 32K context, {SWING_SLOTS} slots per lane; no submission.",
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
    parser.add_argument("--tag", required=True)
    parser.add_argument("--adapter-dir")
    parser.add_argument("--dataset")
    parser.add_argument("--name")
    parser.add_argument("--guard", action="store_true",
                        help="adapter_guard: eager-mode fallback on gate failure + in-run adapter monitor")
    a = parser.parse_args()
    print(build(rounds=a.rounds, tag=a.tag, adapter_dir=a.adapter_dir, dataset=a.dataset, name=a.name, guard=a.guard))
