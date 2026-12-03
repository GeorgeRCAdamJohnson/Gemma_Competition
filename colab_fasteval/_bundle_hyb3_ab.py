"""Bundle for the 39-task A/B, C_v11 vs H3_parallel (current arms_hyb build), with per-arm concurrency so both arms
put the same load on the L4: C_v11 12 tasks at once (12 streams), H3 4 tasks at once (3 branches each = 12 streams).
12 streams per lane is the validated E4B setting (steering gpu-usage rule 3). Writes colab_fasteval/_hyb3_ab_inputs.tar."""
import io, json, tarfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]
ARMS = R / "colab_fasteval" / "arms_hyb"
ARM_CONC = {"C_v11": 12, "H3_parallel": 4}
tasks = [json.loads(l) for l in (R / "Outputs/_ep4d_err/tasks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
ids = [t["instance_id"] for t in tasks]
assert len(ids) == 39


def control_rates():
    """Historical v1.1 no-LoRA control solve rate per task (6 Kaggle kernels, ~60 attempts per task)."""
    import sys
    from collections import defaultdict
    sys.path.insert(0, str(R))
    from kaggle_pkg.tool_lora_runner import verified_solve
    acc = defaultdict(lambda: [0, 0])
    for k in ("e4b-v11-ep2-ab-r10-a", "e4b-v11-ep2-ab-r10-b", "e4b-v11-ep3-ab-r10-c", "e4b-v11-ep4-ab-r10-e",
              "e4b-v11-lora-ab-r10-a", "e4b-v11-lora-ab-r10-b"):
        d = json.loads((R / f"Outputs/{k}/results/lora_progress.json").read_text())
        for r in (x for g in (d["tasks"] if isinstance(d, dict) else d) for x in (g if isinstance(g, list) else [g])):
            if r["arm"] == "control" and not str(r.get("status", "")).startswith("not_started"):
                acc[r["id"]][1] += 1; acc[r["id"]][0] += bool(verified_solve(r, arm="base"))
    return {t: round(s / n, 3) for t, (s, n) in acc.items() if n}


RATES = control_rates()
print("expected control solves per 39-task pass:", round(sum(RATES.get(t, 0) for t in ids), 2))


def add(tar, name, data):
    info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


driver = (R / "colab_fasteval/gpu_ab_run.py").read_bytes()
assert b"arm_conc.json" in driver, "driver lacks per-arm concurrency"
with tarfile.open(R / "colab_fasteval" / "_hyb3_ab_inputs.tar", "w") as tar:
    add(tar, "ab_tasks.json", json.dumps(ids).encode())
    add(tar, "tasks.jsonl", "".join(json.dumps(t) + "\n" for t in tasks).encode())
    add(tar, "gpu_ab_run.py", driver)
    add(tar, "arm_conc.json", json.dumps(ARM_CONC).encode())
    add(tar, "task_rates.json", json.dumps(RATES).encode())
    n = 0
    for arm in ARM_CONC:
        for p in sorted((ARMS / arm).rglob("*")):
            if p.is_file():
                add(tar, "arms/" + p.relative_to(ARMS).as_posix(), p.read_bytes()); n += 1
print("_hyb3_ab_inputs.tar", len(ids), "tasks,", n, "arm files, per-arm conc", ARM_CONC)
