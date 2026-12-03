"""Make the Colab input bundles for the best-of-3 A/B (format of _context_history_inputs.tar: ab_tasks.json,
tasks.jsonl, gpu_ab_run.py, arms/<arm>/...).
  _bok_inputs.tar        39-task v1.1 cohort, arms C_v11 + K3_parallel (main A/B)
  _bok_smoke_inputs.tar  8 of those tasks (smoke: plumbing, path compliance, time)"""
import io
import json
import tarfile
from pathlib import Path

R = Path(__file__).resolve().parents[1]
ARMS = R / "colab_fasteval" / "arms_hyb"
tasks = [json.loads(l) for l in (R / "Outputs/_ep4d_err/tasks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
ids = [t["instance_id"] for t in tasks]
cohort = json.loads((R / "Outputs/_ep4d_err/ab_tasks.json").read_text())
cohort = cohort if isinstance(cohort, list) else cohort.get("task_ids", ids)
assert sorted(cohort) == sorted(ids) and len(ids) == 39, (len(ids), len(cohort))
SMOKE = ["fastapi_14463", "rich_3067", "fastapi_9425", "rich_3894", "fastapi_14077", "fastapi_14786", "rich_3905",
         "fastapi_14301"]
assert set(SMOKE) <= set(ids)


def add(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


for out, sel, ARM_SET in (("_hyb3_inputs.tar", ids, ("C_v11", "H3_parallel")), ("_hyb5_inputs.tar", ids, ("C_v11", "H5_parallel")), ("_hyb_smoke_inputs.tar", SMOKE, ("C_v11", "H3_parallel", "H5_parallel"))):
    with tarfile.open(R / "colab_fasteval" / out, "w") as tar:
        add(tar, "ab_tasks.json", json.dumps(sel).encode())
        add(tar, "tasks.jsonl", "".join(json.dumps(t) + "\n" for t in tasks if t["instance_id"] in sel).encode())
        add(tar, "gpu_ab_run.py", (R / "colab_fasteval/gpu_ab_run.py").read_bytes())
        n = 0
        for arm in ARM_SET:
            for p in sorted((ARMS / arm).rglob("*")):
                if p.is_file():
                    add(tar, "arms/" + p.relative_to(ARMS).as_posix(), p.read_bytes())
                    n += 1
    print(out, len(sel), "tasks,", n, "arm files")
