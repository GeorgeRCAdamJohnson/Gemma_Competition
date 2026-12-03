"""Paired E4B prompt A/B: frozen repair-decisions v1 policy (control) vs the same policy + order-robust search rule.

All 39 Seed39 cohort tasks x --rounds x 2 arms, 12 slots per L4 lane, workspaces on /tmp (scorer-like file order;
memory_isolated_runner change of 2026-11-25). Both arms use the shipped repair_decisions_v1 adapter on the fixer and
the base verifier; the ONLY policy difference is the SEARCH RULE paragraph in sub_agents/prompts/fixer.md.
Pre-registration: GEMMA_EXPERIMENT_LOG.md 2026-11-25 "search-rule A/B". No leaderboard submission.

usage: python -m kaggle_pkg._build_e4b_search_rule_ab --rounds 10
"""
import argparse
import ast
import base64
import gzip
import io
import json
import tarfile

from kaggle_pkg._build_e4b_slots_check import PARENT_ARM, RUN_PATH, SOURCE, replace_once
from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import SWING_MAX_ROUNDS, SWING_NOTEBOOK_SECONDS, SWING_SLOTS

ISOLATED_PATH = "support/kaggle_pkg/memory_isolated_runner.py"
CONTROL_ARM = "C_control"
STEP1 = ("1. Read the problem statement. Extract the file/function/error AND the exact contract (messages, variants, "
         "every field named). Find the code with 1 `run_command` grep, or `read_file` for a whole file. Then call "
         "`get_status` (free) to see where you stand.")
RULE = ("   SEARCH RULE: command output is silently cut at 5,000 characters (there is no marker) and `grep -r` "
        "lists files in no fixed order, so a long result can hide the file you need. For a repo-wide search, list "
        "file names first: `grep -rlI '<term>' . --exclude-dir=.git | sort` (add `--include='*.py'` when you only "
        "want code), then grep or read inside the files it lists. If a search prints a long block of matches, assume "
        "it was cut off: never conclude a file is absent; narrow the search (a directory, `--include`, or a more "
        "specific term) and re-run.")


def build(*, rounds, output_root=ROOT / "Outputs"):
    title = f"E4B Search Rule AB R{rounds}"
    notebook_name = title.lower().replace(" ", "-")
    slug = f"comfyops/{notebook_name}"
    destination = output_root / f"{notebook_name}-package"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    metadata, parent = preflight(SOURCE)
    task_ids = list(parent["task_ids"])
    if len(task_ids) != 39 or len(set(task_ids)) != 39:
        raise ValueError("Frozen Seed39 cohort changed")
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
    for path in (RUN_PATH, ISOLATED_PATH):
        if path not in files:
            raise ValueError(f"Frozen bundle has no {path} to replace")
    files[RUN_PATH] = (ROOT / "kaggle_pkg" / "tool_lora_runner.py").read_bytes()
    files[ISOLATED_PATH] = (ROOT / "kaggle_pkg" / "memory_isolated_runner.py").read_bytes()
    prefix = f"arms/{PARENT_ARM}/"
    policy = {name.removeprefix(prefix): raw for name, raw in files.items() if name.startswith(prefix)}
    control_hashes = {name: digest(raw) for name, raw in sorted(policy.items())}
    if control_hashes != parent["treatment_file_hashes"]:
        raise ValueError("Policy differs from the frozen repair-decisions policy")
    # Control arm = frozen policy, byte-identical; treatment = same + SEARCH RULE paragraph.
    for name, raw in policy.items():
        files[f"arms/{CONTROL_ARM}/{name}"] = raw
    fixer_key = f"{prefix}sub_agents/prompts/fixer.md"
    fixer = files[fixer_key].decode("utf-8")
    if fixer.count(STEP1) != 1:
        raise ValueError("Fixer step-1 anchor not found exactly once")
    files[fixer_key] = fixer.replace(STEP1, STEP1 + "\n" + RULE, 1).encode("utf-8")
    rule_hashes = {name.removeprefix(prefix): digest(raw) for name, raw in sorted(files.items())
                   if name.startswith(prefix)}
    changed = sorted(n for n in rule_hashes if rule_hashes[n] != control_hashes.get(n))
    if changed != ["sub_agents/prompts/fixer.md"]:
        raise ValueError(f"Unexpected treatment diff: {changed}")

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
    # Give the control arm the same adapter files as the treatment arm.
    anchor = "ADAPTERS = discover_adapters(str(AGENT), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)\n"
    stage = replace_once(stage, anchor, anchor + (
        f'CONTROL = WORK / "arms" / "{CONTROL_ARM}"\n'
        'shutil.copytree(destination, CONTROL / "adapters" / "repair_decisions_v1")\n'
        'assert set(discover_adapters(str(CONTROL), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS).adapters) == '
        '{"repair_decisions_v1"}\n'))
    stage = replace_once(stage, "G_startup; fixer adapter only; verifier unchanged",
                         f"search-rule A/B; control vs rule; 39 tasks x {rounds} x 2; {SWING_SLOTS} slots; /tmp")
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
        "# E4B search-rule A/B\n",
        f"Frozen repair-decisions v1 policy vs the same + order-robust search rule; 39 tasks x {rounds} rounds x 2 "
        f"arms, {SWING_SLOTS} slots per L4 lane, workspaces on /tmp. No leaderboard submission.\n"]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    metadata.update(id=slug, title=title, code_file=f"{notebook_name}.ipynb")
    executions = 39 * 2 * rounds
    registration = dict(
        parent, slug=slug, notebook_sha256=digest(raw_notebook), bundle_sha256=bundle_hash, task_ids=task_ids,
        parent_slug=parent["slug"], parent_version=2, parent_notebook_sha256=parent["notebook_sha256"],
        rounds=rounds, round_labels=list(range(1, rounds + 1)), slots_per_lane=SWING_SLOTS,
        concurrency_per_gpu={f"gpu{g}": SWING_SLOTS for g in range(4)},
        notebook_seconds=SWING_NOTEBOOK_SECONDS, baseline_file_hashes=control_hashes,
        treatment_file_hashes=rule_hashes,
        arm_hashes={CONTROL_ARM: digest(json.dumps(control_hashes, sort_keys=True).encode()),
                    PARENT_ARM: digest(json.dumps(rule_hashes, sort_keys=True).encode())},
        search_rule_text=RULE, sandbox_root="/tmp",
        comparison="Paired: each task x round runs once under the frozen repair-decisions v1 policy (control) and "
                   "once with the SEARCH RULE paragraph added to the fixer prompt (rule). Workspaces on /tmp.",
        criteria={
            **parent["criteria"],
            "expected_tasks": 39, "expected_executions": executions, "round_labels": list(range(1, rounds + 1)),
            "order_sensitive_tasks": ["fastapi_11194", "fastapi_14372", "fastapi_14419", "fastapi_14492",
                                      "fastapi_14873", "fastapi_15589", "fastapi_5624", "rich_2725", "rich_2943",
                                      "rich_3063", "rich_3067", "rich_3718", "rich_3777"],
            "complete_rule": f"Usable if >= 90% of {executions} executions start and >= 95% of started attempts are "
                             "real-graded; otherwise report as partial and use complete rounds only.",
            "pass_rule": "PASS if (a) rule total verified solves >= control total over all 39 tasks; (b) on the 13 "
                         "order-sensitive tasks the paired solve-rate gain is > 0 with t >= 2; (c) no task that "
                         "control solves >= 9/10 drops below 8/10 under rule; (d) mean attempt time ratio <= 1.10.",
            "mechanism": "Report per arm the share of repo-wide searches using -l, the share of searches whose "
                         "output exceeded 5,000 chars, and gold-file reach before the first edit.",
        },
        resources=f"Private internet-off, four L4s, 32K context, {SWING_SLOTS} slots per lane; "
                  f"{SWING_NOTEBOOK_SECONDS}s notebook cap; no Drive, training or submission.",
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
