"""Freeze rounds 2-10 from the exact published Seed39 diagnostic package."""
import ast
import base64
import gzip
import io
import json
import tarfile

from kaggle_pkg.run_experiment import preflight
from kaggle_pkg._build_tool_lora_kaggle import ROOT, cell, digest
from kaggle_pkg.tool_lora_runner import (
    EVIDENCE_REPEAT_NOTEBOOK_SECONDS, EVIDENCE_REPEAT_ROUNDS, EVIDENCE_REPEAT_SECONDS,
)


SOURCE = ROOT / "Outputs" / "kaggle_e4b_evidence_seed39"
DEST = ROOT / "kaggle_pkg" / "push_e4b_evidence_seed39_r2_r10"
TITLE = "E4B evidence to edit Seed39 rounds 2 to 10"
SLUG = "comfyops/e4b-evidence-to-edit-seed39-rounds-2-to-10"


def build():
    metadata, registration = preflight(SOURCE / "package")
    receipt = json.loads((SOURCE / "receipt.json").read_bytes())
    report = json.loads((SOURCE / "result_report.json").read_bytes())
    if (receipt["version"] != 1 or report["version"] != 1 or report["platform_status"] != "COMPLETE"
            or receipt["notebook_sha256"] != registration["notebook_sha256"]
            or report["experiment_summary"]["recorded"] != len(registration["task_ids"])
            or report["experiment_summary"]["routing_violations"]):
        raise ValueError("Require the original completed, routed Seed39 v1")
    notebook = json.loads((SOURCE / "package" / metadata["code_file"]).read_bytes())
    stage = "".join(notebook["cells"][3]["source"])
    tree = ast.parse(stage)
    encoded = next(ast.literal_eval(n.value.args[0]) for n in tree.body
                   if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "bundle" for t in n.targets))
    payload = base64.b64decode(encoded, validate=True)
    if digest(payload) != registration["bundle_sha256"]:
        raise ValueError("Stage bundle differs from Seed39 registration")
    runner_name = "support/kaggle_pkg/tool_lora_runner.py"
    runner = (ROOT / "kaggle_pkg" / "tool_lora_runner.py").read_bytes()
    stream = io.BytesIO()
    with (tarfile.open(fileobj=io.BytesIO(payload)) as original,
          tarfile.open(fileobj=stream, mode="w") as updated):
        for member in original.getmembers():
            contents = runner if member.name == runner_name else original.extractfile(member).read()
            info = tarfile.TarInfo(member.name)
            info.size = len(contents)
            updated.addfile(info, io.BytesIO(contents))
    bundle = gzip.compress(stream.getvalue(), mtime=0)
    updated_stage = stage.replace(encoded, base64.b64encode(bundle).decode(), 1).replace(
        registration["bundle_sha256"], digest(bundle))
    notebook["cells"][0]["source"] = [
        "# E4B at 32K: Seed39 rounds 2-10\n",
        "Nine additional adapter-only rounds on the exact frozen Seed39 cohort.\n",
        "Same four L4 lanes, eight slots per lane, prompts, model, adapter, and task caps.\n",
        "Compare by task and round to repeat39 descriptively; not a new paired arm.\n",
    ]
    notebook["cells"][3] = cell(updated_stage, 3)
    invocation = "".join(notebook["cells"][4]["source"])
    if invocation.count("evidence_seed=True)") != 1:
        raise ValueError("Original Seed39 invocation no longer matches")
    notebook["cells"][4] = cell(invocation.replace(
        "evidence_seed=True)", f"evidence_seed=True, rounds={EVIDENCE_REPEAT_ROUNDS})"), 4)
    raw = json.dumps(notebook, indent=1).encode()
    metadata.update(id=SLUG, title=TITLE,
                    code_file="e4b-evidence-seed39-r2-r10.ipynb")
    registration.update(
        parent_slug=registration["slug"], parent_version=1,
        parent_notebook_sha256=registration["notebook_sha256"],
        slug=SLUG, notebook_sha256=digest(raw), bundle_sha256=digest(bundle),
        rounds=EVIDENCE_REPEAT_ROUNDS, round_labels=list(range(2, 2 + EVIDENCE_REPEAT_ROUNDS)),
        notebook_seconds=EVIDENCE_REPEAT_NOTEBOOK_SECONDS, eval_seconds=EVIDENCE_REPEAT_SECONDS,
        comparison="Extend the frozen Seed39 v1 with nine additional adapter-only passes; "
                   "compare round and task distributions descriptively to existing base/p5 repeat39.",
        criteria={
            **registration["criteria"],
            "expected_executions": EVIDENCE_REPEAT_ROUNDS * len(registration["task_ids"]),
            "report": "Score and coverage for every round including original v1 separately, "
                      "mean/range/dispersion over complete rounds, counts below 12 and at least 13, "
                      "per-task stability, verified solves, overflows and other errors. No auto-resubmit.",
        },
        resources="Single private internet-off four-L4 job, 10,800s wall (12 device-hours maximum), "
                  "9,600s evaluation, 2,000s task wall; no Drive, training or leaderboard submission.",
    )
    DEST.mkdir()
    (DEST / metadata["code_file"]).write_bytes(raw)
    (DEST / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    (DEST / "registration.json").write_text(json.dumps(registration, indent=2) + "\n", encoding="utf-8")
    preflight(DEST)
    return DEST


if __name__ == "__main__":
    print(build())
