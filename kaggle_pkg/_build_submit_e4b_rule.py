"""Build the E4B submission kernel: the scored repair-decisions v1 packager with ONLY the SEARCH RULE paragraph added
to sub_agents/prompts/fixer.md (after workflow step 1). The resulting fixer.md must equal the tested arm
(sha256 prefix bc683f908632: search-rule A/B rule arm, localize A/B control, 245/780 solves on Seed39).

usage: python -m kaggle_pkg._build_submit_e4b_rule
"""
import base64, hashlib, json, re
from pathlib import Path

from kaggle_pkg._build_e4b_search_rule_ab import RULE, STEP1

K = Path(__file__).resolve().parent
SRC = K / "push_submit_repair_decisions_v1"
DST = K / "push_submit_e4b_rule"
SLUG = "comfyops/gemma-submit-e4b-repair-decisions-v1-rule"
TESTED_FIXER = "bc683f908632"

nb = json.loads((SRC / "repair-decisions-submission.ipynb").read_text(encoding="utf-8"))
code = "".join(nb["cells"][1]["source"])
m = re.search(r'FILES = json\.loads\((".*?")\)\n', code, re.S)
assert m, "FILES literal not found"
files = json.loads(json.loads(m.group(1)))
rel = "sub_agents/prompts/fixer.md"
assert rel in files, sorted(files)
old = base64.b64decode(files[rel])
old_sha = hashlib.sha256(old).hexdigest()
assert old_sha.startswith("d40f144525bf"), old_sha
text = old.decode("utf-8")
assert text.count(STEP1) == 1
new = text.replace(STEP1, STEP1 + "\n" + RULE, 1).encode("utf-8")
new_sha = hashlib.sha256(new).hexdigest()
assert new_sha.startswith(TESTED_FIXER), new_sha
files[rel] = base64.b64encode(new).decode()
code = code.replace(m.group(1), json.dumps(json.dumps(files)), 1)
n_old = code.count(old_sha)
code = code.replace(old_sha, new_sha)
nb["cells"][1]["source"] = code.splitlines(keepends=True)
nb["cells"][0]["source"] = ["# Repair-decisions v1 + SEARCH RULE competition packager\n",
                            "CPU-only packaging: the scored repair-decisions v1 policy and adapter, with the order-robust "
                            "search rule added to fixer.md (tested: 245/780 on Seed39).\n"]
for c in nb["cells"]:
    if c.get("cell_type") == "code":
        c["outputs"] = []
        c["execution_count"] = None
compile(code, "cell1", "exec")
DST.mkdir(exist_ok=True)
name = "repair-decisions-rule-submission.ipynb"
raw = json.dumps(nb, indent=1, ensure_ascii=False).encode("utf-8")
(DST / name).write_bytes(raw)
meta = json.loads((SRC / "kernel-metadata.json").read_text(encoding="utf-8"))
meta.update(id=SLUG, title="Gemma submit E4B repair decisions v1 rule", code_file=name)
(DST / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
reg = json.loads((SRC / "registration.json").read_text(encoding="utf-8"))
reg.update(slug=SLUG, notebook_sha256=hashlib.sha256(raw).hexdigest(), parent_slug=reg["slug"],
           search_rule_text=RULE)
reg.pop("evaluated_notebook_sha256", None)
reg["policy_hashes"][rel] = new_sha
(DST / "registration.json").write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
changed = [k for k in files if base64.b64decode(files[k]) != base64.b64decode(json.loads(json.loads(m.group(1)))[k])]
print(f"wrote {DST}; fixer.md {old_sha[:12]} -> {new_sha[:12]} (hash refs replaced: {n_old}); changed files: {changed}")
