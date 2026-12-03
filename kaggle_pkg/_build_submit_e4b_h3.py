"""Build the E4B H3 hybrid best-of-3 submission kernel (comfyops/gemma-submit-e4b-h3-hybrid) from the submitted
v1.1 t15 no-LoRA packager (push_submit_e4b_v11_t15_nolora). The policy files are colab_fasteval/arms_hyb/H3_parallel
byte-for-byte (the arm run in the A/Bs e4b_hyb3_ab2_e_20261130 and comfyops/e4b-hyb3-ab-kaggle-a), optionally with a
different max_time_minutes.
usage: python -m kaggle_pkg._build_submit_e4b_h3 [--minutes 15]
"""
import argparse, base64, hashlib, json, re
from pathlib import Path
K = Path(__file__).resolve().parent
ROOT = K.parent
SRC = K / "push_submit_e4b_v11_t15_nolora"
TESTED = {"H3_parallel": ("arms_hyb", "188c460d73f4", "h3-hybrid"),       # A/B bundles _hyb3_ab_inputs.tar
          "H3P_parallel": ("arms_h3l", "ceb76ab9da9a", "h3p-hybrid")}     # A/B bundle _h3p_ab_inputs.tar
p = argparse.ArgumentParser()
p.add_argument("--minutes", type=int, default=15)
p.add_argument("--arm", default="H3_parallel", choices=sorted(TESTED))
a = p.parse_args()
ARM = ROOT / "colab_fasteval" / TESTED[a.arm][0] / a.arm
TESTED_ARM_HASH = TESTED[a.arm][1]
sha = lambda b: hashlib.sha256(b).hexdigest()
files = {q.relative_to(ARM).as_posix(): q.read_bytes() for q in sorted(ARM.rglob("*"))
         if q.is_file() and "__pycache__" not in q.parts}
arm_hash = sha(json.dumps({k: sha(v) for k, v in sorted(files.items())}, sort_keys=True).encode())[:12]
assert arm_hash == TESTED_ARM_HASH, f"H3 arm on disk ({arm_hash}) is not the arm under test ({TESTED_ARM_HASH})"
ev = files["eval_config.yaml"].decode()
assert "max_time_minutes: 15" in ev, ev
if a.minutes != 15:
    files["eval_config.yaml"] = ev.replace("max_time_minutes: 15", f"max_time_minutes: {a.minutes}").encode()
tag = TESTED[a.arm][2] if a.minutes == 15 else f"{TESTED[a.arm][2]}-t{a.minutes}"
SLUG = f"comfyops/gemma-submit-e4b-{tag}"
DST = K / f"push_submit_e4b_{tag.replace('-', '_')}"
nb = json.loads((SRC / "e4b-v11-t15-nolora-submission.ipynb").read_text(encoding="utf-8"))
code = "".join(nb["cells"][1]["source"])
fm = re.search(r'FILES = json\.loads\((".*?")\)\n', code, re.S)
hm = re.search(r'HASHES = json\.loads\((".*?")\)\n', code, re.S)
hashes = {k: sha(v) for k, v in files.items()}
code = code.replace(fm.group(1), json.dumps(json.dumps({k: base64.b64encode(v).decode() for k, v in files.items()})), 1)
code = code.replace(hm.group(1), json.dumps(json.dumps(hashes)), 1)
compile(code, "cell1", "exec")
nb["cells"][1]["source"] = code.splitlines(keepends=True)
nb["cells"][0]["source"] = [f"# E4B {a.arm} best-of-3 (3 fixer+check branches in parallel, selector submits)\n",
                            f"v1.1 fixer prompt base; per-branch copies; max_time_minutes {a.minutes}; no LoRA.\n"]
for c in nb["cells"]:
    if c.get("cell_type") == "code":
        c["outputs"] = []
        c["execution_count"] = None
DST.mkdir(exist_ok=True)
name = f"e4b-{tag}-submission.ipynb"
raw = json.dumps(nb, indent=1, ensure_ascii=False).encode("utf-8")
(DST / name).write_bytes(raw)
meta = json.loads((SRC / "kernel-metadata.json").read_text(encoding="utf-8"))
meta.update(id=SLUG, title=f"Gemma submit E4B {tag.replace('-', ' ')}", code_file=name, dataset_sources=[])
(DST / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
out = dict(slug=SLUG, notebook_sha256=sha(raw), source_arm=str(ARM.relative_to(ROOT)).replace("\\", "/"),
           tested_arm_hash=TESTED_ARM_HASH, policy_hashes=hashes, max_time_minutes=a.minutes, lora=False)
(DST / "registration.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print("wrote", DST, "| files", len(files), "| arm", arm_hash, "| minutes", a.minutes)
