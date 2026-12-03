"""Build a private CPU notebook packaging the evaluated repair-decisions policy."""
import ast
import base64
import io
import json
import tarfile

from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.run_experiment import preflight


SOURCE = ROOT / "Outputs" / "kaggle_e4b_repair_decisions_seed39_r1_r5_v2" / "package"
DEST = ROOT / "kaggle_pkg" / "push_submit_repair_decisions_v1"
SLUG = "comfyops/gemma-submit-e4b-repair-decisions-v1"
TITLE = "Gemma submit E4B repair decisions v1"


def build():
    if DEST.exists():
        raise FileExistsError(f"Refusing to overwrite {DEST}")
    metadata, registration = preflight(SOURCE)
    notebook = json.loads((SOURCE / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    tree = ast.parse(stage)
    encoded = next(ast.literal_eval(node.value.args[0]) for node in tree.body
                   if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == "bundle"
                           for target in node.targets))
    payload = base64.b64decode(encoded, validate=True)
    if digest(payload) != registration["bundle_sha256"]:
        raise ValueError("Evaluated bundle hash does not match registration")
    files = {}
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        for member in archive.getmembers():
            prefix = "arms/G_startup_lora/"
            if member.isfile() and member.name.startswith(prefix):
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError(f"Unreadable policy file: {member.name}")
                name = member.name[len(prefix):]
                if name in files:
                    raise ValueError(f"Duplicate policy file: {name}")
                files[name] = source.read()
    hashes = {name: digest(value) for name, value in files.items()}
    if hashes != registration["treatment_file_hashes"]:
        raise ValueError("Policy bytes do not match the evaluated treatment")
    if (registration["adapter_dataset"] != "comfyops/e4b-repair-decisions-v1-pilot"
            or b"adapter: repair_decisions_v1\n" not in files["sub_agents/fixer.yaml"]):
        raise ValueError("Evaluated adapter dataset or fixer route changed")

    encoded_files = {name: base64.b64encode(value).decode() for name, value in files.items()}
    code = f'''import base64, hashlib, json, zipfile
from pathlib import Path

FILES = json.loads({json.dumps(json.dumps(encoded_files, sort_keys=True))})
HASHES = json.loads({json.dumps(json.dumps(hashes, sort_keys=True))})
adapter_hashes = {{
    "adapter_model.safetensors": "{registration["adapter_sha256"]}",
    "adapter_config.json": "{registration["adapter_config_sha256"]}",
}}
matches = [p for p in Path("/kaggle/input").rglob("adapter_model.safetensors")
           if p.parent.name == "{registration["adapter_dataset"].split("/")[-1]}"]
if len(matches) != 1:
    raise RuntimeError(f"Registered private adapter dataset missing or ambiguous: {{matches}}")
content = {{name: base64.b64decode(data, validate=True) for name, data in FILES.items()}}
for name, data in content.items():
    if hashlib.sha256(data).hexdigest() != HASHES[name]:
        raise RuntimeError(f"Policy hash mismatch: {{name}}")
for name, expected in adapter_hashes.items():
    data = (matches[0].parent / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError(f"Adapter hash mismatch: {{name}}")
    content[f"adapters/repair_decisions_v1/{{name}}"] = data
output = Path("/kaggle/working/submission.zip")
with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for name, data in sorted(content.items()):
        archive.writestr(name, data)
with zipfile.ZipFile(output) as archive:
    if set(archive.namelist()) != set(content) or archive.testzip() is not None:
        raise RuntimeError("Submission archive integrity check failed")
    if any(archive.read(name) != data for name, data in content.items()):
        raise RuntimeError("Submission archive content mismatch")
print("SUBMISSION_READY", hashlib.sha256(output.read_bytes()).hexdigest(),
      "files", len(content), flush=True)
'''
    packaged = {
        "nbformat": 4, "nbformat_minor": 5, "metadata": notebook["metadata"],
        "cells": [
            {"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [
                "# Repair-decisions v1 competition packager\n",
                "CPU-only packaging of the tested fixer policy and private mapped adapter.\n",
            ]},
            cell(code, 1),
        ],
    }
    kernel = {
        "id": SLUG, "title": TITLE, "code_file": "repair-decisions-submission.ipynb",
        "language": "python", "kernel_type": "notebook", "is_private": True,
        "enable_gpu": False, "enable_tpu": False, "enable_internet": False,
        "keywords": [], "dataset_sources": [registration["adapter_dataset"]],
        "kernel_sources": [], "competition_sources": ["gemma-4-developer-agent"],
        "model_sources": [], "docker_image": metadata["docker_image"], "machine_shape": "None",
    }
    raw = json.dumps(packaged, indent=1).encode()
    receipt = {
        "slug": SLUG, "notebook_sha256": digest(raw),
        "evaluated_notebook_sha256": registration["notebook_sha256"],
        "policy_hashes": hashes, "adapter_sha256": registration["adapter_sha256"],
        "adapter_config_sha256": registration["adapter_config_sha256"],
        "adapter_dataset": registration["adapter_dataset"],
    }
    DEST.mkdir()
    (DEST / kernel["code_file"]).write_bytes(raw)
    (DEST / "kernel-metadata.json").write_text(json.dumps(kernel, indent=2) + "\n", encoding="utf-8")
    (DEST / "registration.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return DEST


if __name__ == "__main__":
    print(build())
