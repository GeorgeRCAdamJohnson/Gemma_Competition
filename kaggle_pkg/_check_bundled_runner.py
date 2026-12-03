"""Confirm the runner inside a package's bundle is byte-identical to kaggle_pkg/tool_lora_runner.py."""
import ast, base64, hashlib, io, json, sys, tarfile
from pathlib import Path

pkg = Path(sys.argv[1])
nb = json.loads(next(pkg.glob("*.ipynb")).read_bytes())
for cell in nb["cells"]:
    src = "".join(cell["source"])
    if "bundle =" not in src:
        continue
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "bundle" for t in node.targets):
            raw = base64.b64decode(ast.literal_eval(node.value.args[0]))
            with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
                for m in tar.getmembers():
                    if m.name.endswith("tool_lora_runner.py"):
                        data = tar.extractfile(m).read()
                        local = Path("kaggle_pkg/tool_lora_runner.py").read_bytes()
                        print(m.name, hashlib.sha256(data).hexdigest()[:12], "identical" if data == local else "DIFFERENT",
                              "| has REPEAT_TOLERANCE", b"REPEAT_TOLERANCE" in data, "| has warmup", b"warmup" in data)
