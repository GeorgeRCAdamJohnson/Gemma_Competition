"""Paired E4B A/B: submitted v1 rule pack vs the same pack with gate v1.1 (check.py only).

control = repair-decisions v1 + SEARCH RULE (= the submitted pack; fixer.md bc683f908632, check.py fe272eab6e6f)
treat   = control with skills/submit-gate/scripts/check.py replaced by gate v1.1 (Outputs/gate_v2/check_v11.py):
          when pytest does not complete on the ORIGINAL code, keep only test files that run on the original code;
          none left -> ACCEPTED (no comparable test). Only check.py differs.
Tasks: those where v1's 'cannot compare' reject fires in the recorded v1-rule attempts or rejects gold in the replay.
12 slots per L4 lane, /tmp workspaces, both arms keep the repair_decisions_v1 adapter.

usage: python -m kaggle_pkg._build_e4b_gate11_ab --rounds 10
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

TASKS = ["fastapi_14873", "fastapi_14372", "fastapi_14077", "rich_4070", "rich_3454", "fastapi_9555",
         "fastapi_14616", "rich_2943"]
GATE = "skills/submit-gate/scripts/check.py"


def build(*, rounds, output_root=ROOT / "Outputs"):
    title = f"E4B Gate11 AB R{rounds}"
    notebook_name = title.lower().replace(" ", "-")
    slug = f"comfyops/{notebook_name}"
    destination = output_root / f"{notebook_name}-package"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    metadata, parent = preflight(SOURCE)
    task_ids = list(parent["task_ids"])
    assert all(t in task_ids for t in TASKS), [t for t in TASKS if t not in task_ids]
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
    for name, raw in frozen.items():
        files[f"arms/{CONTROL_ARM}/{name}"] = raw
    files[f"arms/{CONTROL_ARM}/sub_agents/prompts/fixer.md"] = rule_md
    files[f"{prefix}sub_agents/prompts/fixer.md"] = rule_md
    files[f"{prefix}{GATE}"] = v11
    control_hashes = {n.removeprefix(f"arms/{CONTROL_ARM}/"): digest(v) for n, v in sorted(files.items())
                      if n.startswith(f"arms/{CONTROL_ARM}/")}
    treat_hashes = {n.removeprefix(prefix): digest(v) for n, v in sorted(files.items()) if n.startswith(prefix)}
    changed = sorted(n for n in treat_hashes if treat_hashes[n] != control_hashes.get(n))
    if changed != [GATE]:
        raise ValueError(f"Unexpected treatment diff: {changed}")
    sub_reg = json.loads((ROOT / "kaggle_pkg" / "push_submit_e4b_rule" / "registration.json").read_text())
    if {k: control_hashes[k] for k in sub_reg["policy_hashes"]} != sub_reg["policy_hashes"]:
        raise ValueError("Control arm is not the submitted v1 rule pack")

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
    anchor = "ADAPTERS = discover_adapters(str(AGENT), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)\n"
    stage = replace_once(stage, anchor, anchor + (
        f'CONTROL = WORK / "arms" / "{CONTROL_ARM}"\n'
        'shutil.copytree(destination, CONTROL / "adapters" / "repair_decisions_v1")\n'
        'assert set(discover_adapters(str(CONTROL), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS).adapters) == '
        '{"repair_decisions_v1"}\n'))
    stage = replace_once(stage, "G_startup; fixer adapter only; verifier unchanged",
                         f"gate11 A/B; v1 rule pack vs +gate v1.1; {len(TASKS)} x {rounds} x 2; {SWING_SLOTS} slots; /tmp")
    runtime = "".join(notebook["cells"][2]["source"])
    notebook["cells"][2] = cell(
        runtime + '\nif (adk_submission.__version__, swegemma.__version__) != ("0.2.13", "0.2.11"):\n'
        '    raise RuntimeError("Registered ADK submission/evaluator versions were not mounted")\n', 2)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][4] = cell(
        "from kaggle_pkg.tool_lora_runner import run\n"
        f"GATE11_TASKS = {TASKS!r}\n"
        "run(WORK, AGENT, TASKS, [t for t in TASK_IDS if t in GATE11_TASKS], SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,\n"
        f"    rounds={rounds}, prompt_compare=True, control_agent=CONTROL)\n", 4)
    notebook["cells"][0]["source"] = [
        "# E4B gate v1.1 A/B\n",
        f"Submitted v1 rule pack vs the same pack with gate v1.1; {len(TASKS)} tasks x {rounds} x 2; /tmp workspaces.\n"]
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
        search_rule_text=RULE, sandbox_root="/tmp",
        comparison="Paired: control = submitted v1 rule pack; rule = control + gate v1.1 check.py. Only check.py differs.",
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
    print(build(rounds=parser.parse_args().rounds))
