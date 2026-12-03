"""Single-arm E4B stack run: repair-decisions v1 + SEARCH RULE + fixer LoRA (the A/B's passing rule arm) + verifier
`include_contents: none` (the verifier no longer loads the whole session history at the fixer->verifier handoff).

Policy = frozen G_startup_lora files with exactly two edits: the SEARCH RULE paragraph after fixer step 1
(sub_agents/prompts/fixer.md, identical text to the passing A/B arm) and `include_contents: none` added to
sub_agents/verifier.yaml. Fixer LoRA kept. 39 cohort tasks x --rounds, 12 slots per L4 lane, workspaces on /tmp.
Compared with the A/B rule arm and the localize A/B control arm (same policy minus the verifier line). No submission.

usage: python -m kaggle_pkg._build_e4b_stack_vnone --rounds 10
"""
import argparse
import ast
import base64
import gzip
import io
import json
import tarfile

from kaggle_pkg._build_e4b_search_rule_ab import ISOLATED_PATH, RULE, STEP1
from kaggle_pkg._build_e4b_slots_check import PARENT_ARM, RUN_PATH, SOURCE, replace_once
from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight
from kaggle_pkg.tool_lora_runner import SWING_MAX_ROUNDS, SWING_NOTEBOOK_SECONDS, SWING_SLOTS

VERIFIER_ANCHOR = "model: gemma-4-e4b-it-qat-w4a16-ct\n"
VNONE = "include_contents: none\n"


def build(*, rounds, output_root=ROOT / "Outputs"):
    title = f"E4B Stack Vnone R{rounds}"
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
    base_hashes = {n.removeprefix(prefix): digest(v) for n, v in sorted(files.items()) if n.startswith(prefix)}
    if base_hashes != parent["treatment_file_hashes"]:
        raise ValueError("Policy differs from the frozen repair-decisions policy")
    fixer_md, verifier_yaml = f"{prefix}sub_agents/prompts/fixer.md", f"{prefix}sub_agents/verifier.yaml"
    md = files[fixer_md].decode("utf-8")
    if md.count(STEP1) != 1:
        raise ValueError("Fixer step-1 anchor not found exactly once")
    files[fixer_md] = md.replace(STEP1, STEP1 + "\n" + RULE, 1).encode("utf-8")
    yml = files[verifier_yaml].decode("utf-8")
    if yml.count(VERIFIER_ANCHOR) != 1 or "include_contents" in yml:
        raise ValueError("Verifier yaml anchor not found exactly once or include_contents already set")
    files[verifier_yaml] = yml.replace(VERIFIER_ANCHOR, VERIFIER_ANCHOR + VNONE, 1).encode("utf-8")
    if "adapter: repair_decisions_v1" not in files[f"{prefix}sub_agents/fixer.yaml"].decode("utf-8"):
        raise ValueError("Fixer LoRA line missing")
    policy_hashes = {n.removeprefix(prefix): digest(v) for n, v in sorted(files.items()) if n.startswith(prefix)}
    changed = sorted(n for n in policy_hashes if policy_hashes[n] != base_hashes.get(n))
    if changed != ["sub_agents/prompts/fixer.md", "sub_agents/verifier.yaml"]:
        raise ValueError(f"Unexpected policy diff: {changed}")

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
    stage = replace_once(stage, "G_startup; fixer adapter only; verifier unchanged",
                         f"rule + LoRA + verifier include_contents none; 39 tasks x {rounds}; {SWING_SLOTS} slots; /tmp")
    runtime = "".join(notebook["cells"][2]["source"])
    notebook["cells"][2] = cell(
        runtime + '\nif (adk_submission.__version__, swegemma.__version__) != ("0.2.13", "0.2.11"):\n'
        '    raise RuntimeError("Registered ADK submission/evaluator versions were not mounted")\n', 2)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][4] = cell(
        "from kaggle_pkg.tool_lora_runner import run\n"
        "run(WORK, AGENT, TASKS, TASK_IDS, SNAPS, MODEL_PATH, SMOKE_PROMPT, ADAPTERS,\n"
        f"    rounds={rounds}, cohort_repeat=True, cohort_lora=True)\n", 4)
    notebook["cells"][0]["source"] = [
        "# E4B stack: repair-decisions v1 + search rule + LoRA + verifier include_contents none\n",
        f"Single arm, LoRA fixer, 39 tasks x {rounds} rounds, {SWING_SLOTS} slots per L4 lane, /tmp workspaces.\n"]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    metadata.update(id=slug, title=title, code_file=f"{notebook_name}.ipynb")
    executions = 39 * rounds
    registration = dict(
        parent, slug=slug, notebook_sha256=digest(raw_notebook), bundle_sha256=bundle_hash, task_ids=task_ids,
        parent_slug=parent["slug"], parent_version=2, parent_notebook_sha256=parent["notebook_sha256"],
        rounds=rounds, round_labels=list(range(1, rounds + 1)), slots_per_lane=SWING_SLOTS,
        concurrency_per_gpu={f"gpu{g}": SWING_SLOTS for g in range(4)}, notebook_seconds=SWING_NOTEBOOK_SECONDS,
        baseline_file_hashes=base_hashes, treatment_file_hashes=policy_hashes,
        arm_hashes={PARENT_ARM: digest(json.dumps(policy_hashes, sort_keys=True).encode())},
        search_rule_text=RULE, sandbox_root="/tmp", fixer_adapter="repair_decisions_v1", verifier_include_contents="none",
        comparison="Single arm stack: repair-decisions v1 + SEARCH RULE + LoRA + verifier include_contents none; "
                   "compared with comfyops/e4b-search-rule-ab-r10 arm 'rule' and comfyops/e4b-localize-ab-r10 arm "
                   "'control' (same policy without the verifier line, same harness, /tmp).",
        criteria={**parent["criteria"], "expected_tasks": 39, "expected_executions": executions,
                  "round_labels": list(range(1, rounds + 1)),
                  "read": "Primary: overflow rate and handoff overflows (fixer DONE then overflow) vs the reference arms. "
                          "Keep in stack if overflow drops and verified solves per round are within 1.0 of the "
                          "reference mean; mean attempt seconds reported."},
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
