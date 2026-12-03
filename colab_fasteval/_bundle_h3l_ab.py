"""Bundle for the crash-fix A/B, H3_parallel vs H3L_parallel (colab_fasteval/arms_h3l), same 39 tasks, task rates and
driver as _hyb3_ab_inputs.tar; both arms 4 tasks per lane (3 branches each = 12 streams). Writes _h3l_ab_inputs.tar."""
import io, json, tarfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]
ARMS = R / "colab_fasteval" / "arms_h3l"
import sys
B_ARM = sys.argv[1] if len(sys.argv) > 1 else "H3L_parallel"
ARM_CONC = {"H3_parallel": 4, B_ARM: 4}
with tarfile.open(R / "colab_fasteval" / "_hyb3_ab_inputs.tar") as t:
    base = {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile() and not m.name.startswith("arms/")}


def add(tar, name, data):
    info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


with tarfile.open(R / "colab_fasteval" / ("_%s_ab_inputs.tar" % B_ARM.split("_")[0].lower()), "w") as tar:
    for name in ("ab_tasks.json", "tasks.jsonl", "task_rates.json"):
        add(tar, name, base[name])
    add(tar, "gpu_ab_run.py", (R / "colab_fasteval/gpu_ab_run.py").read_bytes())
    add(tar, "arm_conc.json", json.dumps(ARM_CONC).encode())
    n = 0
    for arm in ARM_CONC:
        for p in sorted((ARMS / arm).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                add(tar, "arms/" + p.relative_to(ARMS).as_posix(), p.read_bytes()); n += 1
print("_%s_ab_inputs.tar" % B_ARM.split("_")[0].lower(), len(json.loads(base["ab_tasks.json"])), "tasks,", n, "arm files, per-arm conc", ARM_CONC)
