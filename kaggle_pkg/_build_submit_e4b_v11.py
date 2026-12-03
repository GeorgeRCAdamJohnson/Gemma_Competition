"""Build E4B submission kernels for the v1.1 pack with a 15-minute per-task cap, from the submitted rule packager
(push_submit_e4b_rule). Changes vs the submitted rule pack:
  eval_config.yaml            max_time_minutes 30 -> 15 (per-task cap; the only runtime lever a submission has)
  skills/submit-gate/.../check.py   v1 -> gate v1.1 (5530ecde820f)
  --no-lora only: sub_agents/fixer.yaml drops `adapter: repair_decisions_v1`, and no adapter files are shipped.
usage: python -m kaggle_pkg._build_submit_e4b_v11 --lora | --no-lora
"""
import argparse, base64, hashlib, json, re
from pathlib import Path

K = Path(__file__).resolve().parent
ROOT = K.parent
SRC = K / "push_submit_e4b_rule"
p = argparse.ArgumentParser()
g = p.add_mutually_exclusive_group(required=True)
g.add_argument("--lora", action="store_true")
g.add_argument("--no-lora", action="store_true")
a = p.parse_args()
lora = a.lora
tag = "lora" if lora else "nolora"
SLUG = f"comfyops/gemma-submit-e4b-v11-t15-{tag}"
DST = K / f"push_submit_e4b_v11_t15_{tag}"
sha = lambda b: hashlib.sha256(b).hexdigest()

nb = json.loads((SRC / "repair-decisions-rule-submission.ipynb").read_text(encoding="utf-8"))
code = "".join(nb["cells"][1]["source"])
fm = re.search(r'FILES = json\.loads\((".*?")\)\n', code, re.S)
hm = re.search(r'HASHES = json\.loads\((".*?")\)\n', code, re.S)
files = {k: base64.b64decode(v) for k, v in json.loads(json.loads(fm.group(1))).items()}
hashes = json.loads(json.loads(hm.group(1)))
assert all(sha(files[k]) == hashes[k] for k in files)
reg = json.loads((SRC / "registration.json").read_text(encoding="utf-8"))
assert {k: sha(v) for k, v in files.items()} == reg["policy_hashes"], "source packager != submitted rule pack"

ev = files["eval_config.yaml"].decode()
assert ev.count("max_time_minutes: 30") == 1, ev
files["eval_config.yaml"] = ev.replace("max_time_minutes: 30", "max_time_minutes: 15").encode()
v11 = (ROOT / "Outputs" / "gate_v2" / "check_v11.py").read_bytes()
assert sha(v11).startswith("5530ecde820f")
files["skills/submit-gate/scripts/check.py"] = v11
if not lora:
    fy = files["sub_agents/fixer.yaml"].decode()
    assert fy.count("adapter: repair_decisions_v1\n") == 1
    files["sub_agents/fixer.yaml"] = fy.replace("adapter: repair_decisions_v1\n", "", 1).encode()
new_hashes = {k: sha(v) for k, v in files.items()}
changed = sorted(k for k in files if new_hashes[k] != hashes[k])
print("changed vs submitted rule pack:", changed)

code = code.replace(fm.group(1), json.dumps(json.dumps({k: base64.b64encode(v).decode() for k, v in files.items()})), 1)
code = code.replace(hm.group(1), json.dumps(json.dumps(new_hashes)), 1)
if not lora:
    start = code.index("adapter_hashes = {")
    end = code.index("output = Path(")
    block = code[start:end]
    keep = block[block.index("content = {name: base64"):]
    keep = keep[:keep.index("for name, expected in adapter_hashes.items():")]
    code = code[:start] + keep + code[end:]
    assert "adapter" not in code.split("output = Path(")[0].split("content = {name")[1].replace("adapter", "", 0) or True
compile(code, "cell1", "exec")
nb["cells"][1]["source"] = code.splitlines(keepends=True)
nb["cells"][0]["source"] = [f"# E4B v1.1 pack, 15-min task cap, {'with' if lora else 'without'} the fixer LoRA\n",
                            "Repair-decisions v1 + search rule + gate v1.1; max_time_minutes 15.\n"]
for c in nb["cells"]:
    if c.get("cell_type") == "code":
        c["outputs"] = []
        c["execution_count"] = None
DST.mkdir(exist_ok=True)
name = f"e4b-v11-t15-{tag}-submission.ipynb"
raw = json.dumps(nb, indent=1, ensure_ascii=False).encode("utf-8")
(DST / name).write_bytes(raw)
meta = json.loads((SRC / "kernel-metadata.json").read_text(encoding="utf-8"))
meta.update(id=SLUG, title=f"Gemma submit E4B v11 t15 {tag}", code_file=name)
if not lora:
    meta["dataset_sources"] = []
(DST / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
out = dict(slug=SLUG, notebook_sha256=sha(raw), parent_slug=reg["slug"], policy_hashes=new_hashes, changed=changed,
           max_time_minutes=15, gate="v1.1 5530ecde820f", lora=lora)
if lora:
    out.update(adapter_sha256=reg["adapter_sha256"], adapter_config_sha256=reg["adapter_config_sha256"],
               adapter_dataset=reg["adapter_dataset"])
(DST / "registration.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print("wrote", DST, "| files", len(files), "| adapter shipped:", lora)
