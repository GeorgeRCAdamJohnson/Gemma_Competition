"""Smoke 6 bundle: the 8 coin-flip tasks (Outputs/_flip8.json), arms C_v11 + H3_parallel from arms_hyb."""
import io, json, tarfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]
ARMS = R / "colab_fasteval" / "arms_hyb"
tasks = [json.loads(l) for l in (R / "Outputs/_ep4d_err/tasks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
pick = json.loads((R / "Outputs/_flip8.json").read_text())
assert len(pick) == 8 and set(pick) <= {t["instance_id"] for t in tasks}


def add(tar, name, data):
    info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


with tarfile.open(R / "colab_fasteval" / "_flip_smoke_inputs.tar", "w") as tar:
    add(tar, "ab_tasks.json", json.dumps(pick).encode())
    add(tar, "tasks.jsonl", "".join(json.dumps(t) + "\n" for t in tasks if t["instance_id"] in pick).encode())
    add(tar, "gpu_ab_run.py", (R / "colab_fasteval/gpu_ab_run.py").read_bytes())
    n = 0
    for arm in ("C_v11", "H3_parallel"):
        for p in sorted((ARMS / arm).rglob("*")):
            if p.is_file():
                add(tar, "arms/" + p.relative_to(ARMS).as_posix(), p.read_bytes()); n += 1
print("_flip_smoke_inputs.tar", len(pick), "tasks,", n, "arm files")
