"""Check the stack package: verifier.yaml has include_contents none, fixer keeps the LoRA, and fixer.md is byte-identical
to the rule arm of the search-rule A/B package (and the localize A/B control)."""
import ast, base64, gzip, hashlib, io, json, sys, tarfile
from pathlib import Path


def bundle_files(pkg):
    pkg = Path(pkg)
    nb = json.loads(next(pkg.glob("*.ipynb")).read_bytes())
    stage = "".join(nb["cells"][3]["source"])
    enc = next(ast.literal_eval(n.value.args[0]) for n in ast.parse(stage).body
               if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "bundle" for t in n.targets))
    raw = gzip.decompress(base64.b64decode(enc))
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        return {m.name: tf.extractfile(m).read() for m in tf.getmembers() if m.isfile()}


new = bundle_files(sys.argv[1])
pre = "arms/G_startup_lora/sub_agents/"
print(new[pre + "verifier.yaml"].decode())
print("fixer.yaml has LoRA:", b"adapter: repair_decisions_v1" in new[pre + "fixer.yaml"])
h = lambda b: hashlib.sha256(b).hexdigest()[:12]
print("new fixer.md", h(new[pre + "prompts/fixer.md"]))
for ref in sys.argv[2:]:
    files = bundle_files(ref)
    for name in sorted(n for n in files if n.endswith("sub_agents/prompts/fixer.md")):
        print(ref, name, h(files[name]))
