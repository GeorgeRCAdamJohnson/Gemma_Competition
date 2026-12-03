"""Freeze a candidate-only fixer prompt diagnostic against saved Seed39 rounds."""
import ast
import base64
import gzip
import io
import json
import re
import tarfile

from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight


SOURCE = ROOT / "kaggle_pkg" / "push_e4b_repair_decisions_seed39_r1_r5_v2"
DEST = ROOT / "kaggle_pkg" / "push_e4b_seed39_evidence_first"
TITLE = "E4B Seed39 Evidence First"
SLUG = "comfyops/e4b-seed39-evidence-first"
PROMPT = "sub_agents/prompts/fixer.md"
PREFIX = "arms/G_startup_lora/"


def revise_prompt(raw):
    text = raw.decode("utf-8")
    text, count = re.subn(
        r"## COMMIT-BY-REMAINING[^\n]*\n.*?(?=## Strategy: conform to the pattern)",
        "## Choose the shortest path to a complete repair\n"
        "- If the issue names an exact symbol and the source confirms it owns the "
        "behavior, make the smallest complete source edit and hand off. Do not "
        "run a separate investigation or a fixer-side test on this path.\n"
        "- Otherwise, read only the source needed to decide which method, state, "
        "or branch owns the behavior. Check whether each named case uses that "
        "same path. Search again only if the result could change your edit.\n"
        "- Reserve calls for the edit. As the budget gets low, stop broad "
        "searching and use the smallest repair supported by what you have read. "
        "Do not edit an unrelated symbol just to produce a patch.\n"
        "- An applied edit only confirms that text changed. Before handing off, "
        "check against the issue and the edit you just made that each named path "
        "is covered. Do not add a tool call when that is already clear.\n\n",
        text, count=1, flags=re.DOTALL,
    )
    if count != 1:
        raise ValueError("Missing original edit timing rules")
    text, count = re.subn(
        r"(?m)^3\. You do NOT submit.*\n4\. A VERIFIER.*\n5\. RETRY RULE:.*$",
        "3. You do not submit and do not have `submit_patch`. Once the applied "
        "edit covers the named behavior, reply with one `DONE:` line naming "
        "the changed file and stop using tools.\n"
        "4. The verifier runs the existing checks and submits. Do not run "
        "tests or try to submit yourself.\n"
        "5. On `RETRY:`, the rejected source edit has been undone. Identify the "
        "original behavior the failure shows was missed, re-read only the "
        "affected source span, and make a materially different fix. Do not "
        "repeat broad exploration or merely suppress the reported error. "
        "Use the same `DONE:` handoff.",
        text, count=1,
    )
    if count != 1 or text.count("Do NOT conclude without a non-empty patch. ") != 1:
        raise ValueError("Missing original handoff rules")
    text = text.replace("Do NOT conclude without a non-empty patch. ", "", 1)
    return text.encode("utf-8")


def build():
    if DEST.exists():
        raise FileExistsError(f"Refusing to overwrite {DEST}")
    metadata, parent = preflight(SOURCE)
    notebook = json.loads((SOURCE / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    encoded = next(
        ast.literal_eval(node.value.args[0])
        for node in ast.parse(stage).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "bundle" for target in node.targets)
    )
    stream = io.BytesIO()
    hashes = {}
    with (tarfile.open(fileobj=io.BytesIO(base64.b64decode(encoded)), mode="r:*") as original,
          tarfile.open(fileobj=stream, mode="w") as updated):
        for member in original.getmembers():
            contents = original.extractfile(member).read()
            if member.name == PREFIX + PROMPT:
                contents = revise_prompt(contents)
            if member.name.startswith(PREFIX):
                hashes[member.name.removeprefix(PREFIX)] = digest(contents)
            info = tarfile.TarInfo(member.name)
            info.size = len(contents)
            updated.addfile(info, io.BytesIO(contents))
    expected = parent["treatment_file_hashes"]
    if hashes.keys() != expected.keys() or {name for name in hashes if hashes[name] != expected[name]} != {PROMPT}:
        raise ValueError("Exactly the fixer prompt must change")

    bundle = gzip.compress(stream.getvalue(), mtime=0)
    bundle_hash = digest(bundle)
    if stage.count(encoded) != 1 or stage.count(parent["bundle_sha256"]) != 2:
        raise ValueError("Unexpected frozen stage layout")
    stage = stage.replace(encoded, base64.b64encode(bundle).decode()).replace(
        parent["bundle_sha256"], bundle_hash)
    notebook["cells"][3] = cell(stage, 3)
    notebook["cells"][0]["source"] = [
        "# E4B Seed39: evidence-first fixer prompt\n",
        "Five candidate-only rounds; historical comparison against ten frozen prior rounds.\n",
        "Same mounted tasks, fixer adapter, verifier, gate, evaluation limits and serving settings.\n",
        "No competition submission.\n",
    ]
    raw_notebook = json.dumps(notebook, indent=1).encode()
    metadata.update(id=SLUG, title=TITLE, code_file="e4b-seed39-evidence-first.ipynb")
    registration = dict(parent, slug=SLUG, notebook_sha256=digest(raw_notebook),
                        bundle_sha256=bundle_hash, parent_slug=parent["slug"], parent_version=2,
                        parent_notebook_sha256=parent["notebook_sha256"], treatment_file_hashes=hashes,
                        arm_hashes={"G_startup_lora": digest(json.dumps(hashes, sort_keys=True).encode())})
    registration["comparison"] = (
        "Five candidate-only rounds vs the ten saved repair-decisions Seed39 rounds: "
        "10,14,11,12,13,10,11,13,11,14 verified resolves. Only fixer.md changes. "
        "Historical screen, not randomized or evidence of transfer to hidden tasks."
    )
    registration["criteria"] = dict(
        parent["criteria"],
        screen="Require full attempt coverage and clean routing, at least 60/195 verified solves "
               "and at least 10% lower median task elapsed time on jointly verified task IDs "
               "(compare task-level medians under each prompt). Report timeouts, overflows, "
               "p95 elapsed time, tool calls, and all-task losses separately; screen is not promotion.",
    )
    DEST.mkdir()
    (DEST / metadata["code_file"]).write_bytes(raw_notebook)
    for name, value in (("kernel-metadata.json", metadata), ("registration.json", registration)):
        (DEST / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    preflight(DEST, for_launch=True)
    return DEST


if __name__ == "__main__":
    print(build())
