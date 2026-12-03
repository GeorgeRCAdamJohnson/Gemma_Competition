"""Paired E4B prompt A/B, proposal 1: two-candidate localization on top of the search-rule pack.

control = frozen repair-decisions v1 policy + SEARCH RULE (the arm that passed comfyops/e4b-search-rule-ab-r10)
rule    = control + LOCALIZE RULE paragraph (only sub_agents/prompts/fixer.md differs between arms)
Both arms keep the shipped repair_decisions_v1 adapter (as tested). 39 cohort tasks x --rounds x 2, 12 slots per L4
lane, workspaces on /tmp. Pre-registration: GEMMA_EXPERIMENT_LOG.md 2026-11-25 "localization A/B".

usage: python -m kaggle_pkg._build_e4b_localize_ab --rounds 10
"""
import argparse
import ast
import base64
import gzip
import io
import json
from pathlib import Path
import tarfile

from kaggle_pkg._build_e4b_search_rule_ab import CONTROL_ARM, ISOLATED_PATH, RULE, STEP1
from kaggle_pkg._build_e4b_slots_check import PARENT_ARM, RUN_PATH, SOURCE, replace_once
from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import SWING_MAX_ROUNDS, SWING_NOTEBOOK_SECONDS, SWING_SLOTS

LOCALIZE = ("   LOCALIZE RULE: before your FIRST edit, name two candidate files: (a) a file whose name or main symbols "
            "match a distinctive word of the task, and (b) the file whose code actually produces the behaviour the "
            "task describes (the function that emits the output, raises the error, or handles that input). If they "
            "differ, read the relevant function in each (one `grep -n -A 20 '<symbol>' <file>` per file) and edit the "
            "file the described behaviour actually flows through. Never edit a file only because its name matches a "
            "symptom word, and never skip a file whose name matches the task's main noun without reading it.")


def build(*, rounds, output_root=ROOT / "Outputs"):
    title = f"E4B Localize AB R{rounds}"
    notebook_name = title.lower().replace(" ", "-")
    slug = f"comfyops/{notebook_name}"
    destination = output_root / f"{notebook_name}-package"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    metadata, parent = preflight(SOURCE)
    task_ids = list(parent["task_ids"])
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
    if md.count(STEP1) != 1:
        raise ValueError("Fixer step-1 anchor not found exactly once")
    control_md = md.replace(STEP1, STEP1 + "\n" + RULE, 1)
    treat_md = md.replace(STEP1, STEP1 + "\n" + RULE + "\n" + LOCALIZE, 1)
    for name, raw in frozen.items():
        files[f"arms/{CONTROL_ARM}/{name}"] = raw
    files[f"arms/{CONTROL_ARM}/sub_agents/prompts/fixer.md"] = control_md.encode("utf-8")
    files[f"{prefix}sub_agents/prompts/fixer.md"] = treat_md.encode("utf-8")
    control_hashes = {n.removeprefix(f"arms/{CONTROL_ARM}/"): digest(v) for n, v in sorted(files.items())
                      if n.startswith(f"arms/{CONTROL_ARM}/")}
    treat_hashes = {n.removeprefix(prefix): digest(v) for n, v in sorted(files.items()) if n.startswith(prefix)}
    changed = sorted(n for n in treat_hashes if treat_hashes[n] != control_hashes.get(n))
    if changed != ["sub_agents/prompts/fixer.md"]:
        raise ValueError(f"Unexpected treatment diff: {changed}")
    ab_reg = json.loads((ROOT / "Outputs" / "e4b-search-rule-ab-r10-package" / "registration.json").read_text())
    if control_hashes != ab_reg["treatment_file_hashes"]:
        raise ValueError("Control arm is not the passing search-rule arm")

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
                         f"localize A/B; search-rule vs +localize; 39 x {rounds} x 2; {SWING_SLOTS} slots; /tmp")
    runtime = "".join(notebook["cells"][2]["source"])
    notebook["cells"][2] = cell(
        runtime + '\nif (adk_submission.__version__, swegemma.__version__) != ("0.2.13", "0.2.11"):\n'
        '    raise RuntimeError("Registered ADK submission/evaluator versions were not mounted")\n', 2)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][4] = cell(
        "from kaggle_pkg.tool_lora_runner import run\n"
        "run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,\n"
        f"    rounds={rounds}, prompt_compare=True, control_agent=CONTROL)\n", 4)
    notebook["cells"][0]["source"] = [
        "# E4B localization A/B (proposal 1)\n",
        f"Search-rule pack vs search-rule pack + LOCALIZE RULE; 39 tasks x {rounds} x 2; /tmp workspaces.\n"]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    metadata.update(id=slug, title=title, code_file=f"{notebook_name}.ipynb")
    variable = json.loads((ROOT / "Outputs" / "localization_variable_tasks.json").read_text())
    executions = 39 * 2 * rounds
    registration = dict(
        parent, slug=slug, notebook_sha256=digest(raw_notebook), bundle_sha256=bundle_hash, task_ids=task_ids,
        parent_slug=parent["slug"], parent_version=2, parent_notebook_sha256=parent["notebook_sha256"],
        rounds=rounds, round_labels=list(range(1, rounds + 1)), slots_per_lane=SWING_SLOTS,
        concurrency_per_gpu={f"gpu{g}": SWING_SLOTS for g in range(4)}, notebook_seconds=SWING_NOTEBOOK_SECONDS,
        baseline_file_hashes=control_hashes, treatment_file_hashes=treat_hashes,
        arm_hashes={CONTROL_ARM: digest(json.dumps(control_hashes, sort_keys=True).encode()),
                    PARENT_ARM: digest(json.dumps(treat_hashes, sort_keys=True).encode())},
        search_rule_text=RULE, localize_rule_text=LOCALIZE, sandbox_root="/tmp",
        comparison="Paired: control = repair-decisions v1 + SEARCH RULE (passing arm of e4b-search-rule-ab-r10); "
                   "rule = control + LOCALIZE RULE. Only fixer.md differs.",
        criteria={**parent["criteria"], "expected_tasks": 39, "expected_executions": executions,
                  "round_labels": list(range(1, rounds + 1)), "localization_variable_tasks": variable,
                  "pass_rule": "VALUE if (a) treatment total verified solves >= control total; (b) on the 17 "
                               "localization-variable tasks EITHER the paired solve gain > 0 with t >= 2 OR the "
                               "first-edit-on-gold rate rises >= 10 pts with the solve gain >= 0; (c) no task control "
                               "solves >= 9/10 drops below 8/10; (d) mean attempt time ratio <= 1.10. No value -> "
                               "proposals 2 and 3 (user decision)."},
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
