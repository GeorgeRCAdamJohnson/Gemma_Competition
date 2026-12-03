"""Build `comfyops/e4b-lora-probe-ep4`: the v1.1 ep4 package (same staging, same adapter dataset) with the run call
switched to lora_probe_only=True (servers + LoRA application probe only, no tasks). ~15-20 min on 4x L4."""
import hashlib, json, shutil
from pathlib import Path

from kaggle_pkg._build_e4b_v11_lora_ab import build
from kaggle_pkg.run_experiment import preflight

ROOT = Path(__file__).resolve().parents[1]
src = build(rounds=1, tag="probe", adapter_dir=str(ROOT / "Outputs/e4b-multiflaw-v1-ep4-20261125/adapter"),
            dataset="comfyops/e4b-multiflaw-v1-ep4", name="Ep4")
dst = ROOT / "Outputs" / "e4b-lora-probe-ep4-package"
if dst.exists():
    shutil.rmtree(dst)
shutil.move(str(src), str(dst))
nbp = next(dst.glob("*.ipynb"))
nb = json.loads(nbp.read_text(encoding="utf-8"))
c4 = "".join(nb["cells"][4]["source"])
old = "prompt_compare=True, control_agent=CONTROL, control_no_lora=True)"
assert c4.count(old) == 1, c4
nb["cells"][4]["source"] = c4.replace(old, "prompt_compare=True, control_agent=CONTROL, control_no_lora=True, lora_probe_only=True)").splitlines(keepends=True)
nb["cells"][0]["source"] = ["# vLLM LoRA application probe (ep4 adapter)\n",
                            "gpu0 default, gpu1 no prefix caching, gpu2 enforce-eager, gpu3 both; no tasks.\n"]
name = "e4b-lora-probe-ep4.ipynb"
raw = json.dumps(nb, indent=1).encode()
nbp.unlink()
(dst / name).write_bytes(raw)
meta = json.loads((dst / "kernel-metadata.json").read_text())
meta.update(id="comfyops/e4b-lora-probe-ep4", title="E4B Lora Probe Ep4", code_file=name)
(dst / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
reg = json.loads((dst / "registration.json").read_text())
reg.update(slug=meta["id"], notebook_sha256=hashlib.sha256(raw).hexdigest(), purpose="vLLM LoRA application probe")
(dst / "registration.json").write_text(json.dumps(reg, indent=2) + "\n")
print(dst, "| run call:", "lora_probe_only=True" in raw.decode())
