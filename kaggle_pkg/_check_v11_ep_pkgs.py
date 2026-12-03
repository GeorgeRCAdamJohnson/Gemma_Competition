import json, sys
from pathlib import Path

WANT = {"ep2": ("comfyops/e4b-multiflaw-v1", "879bbafe"), "ep4": ("comfyops/e4b-multiflaw-v1-ep4", "86d1b8e4")}
for pkg in sys.argv[1:]:
    p = Path(pkg)
    meta = json.loads((p / "kernel-metadata.json").read_text())
    nb = (p / next(x.name for x in p.glob("*.ipynb"))).read_text(encoding="utf-8")
    reg = json.loads((p / "registration.json").read_text())
    ep = "ep2" if "ep2" in p.name else "ep4"
    ds, sha = WANT[ep]
    sw = reg.get("adapter_swap") or {}
    print(f"{p.name}: id {meta['id']} | dataset ok {ds in meta['dataset_sources'] and not any('pilot' in d for d in meta['dataset_sources'])} "
          f"| sha in stage {nb.count(sw.get('adapter_sha256', 'x'))} (want 3), startswith {sw.get('adapter_sha256', '')[:8] == sha} "
          f"| pilot sha left {nb.count('9f6b42913234eb5b9ff27a9c686bb68348c29403ca0ba9c761c8d6538827cc85')} "
          f"| control_no_lora {'control_no_lora=True' in nb}")
