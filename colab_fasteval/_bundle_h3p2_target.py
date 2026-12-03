"""Targeted bundle: H3P_parallel vs H3P2_parallel on the 22 tasks where H3/H3P fail or crash (Outputs/_pick_targets.py),
same tasks.jsonl / rates / driver as the 39-task bundles. Writes colab_fasteval/_h3p2_target_inputs.tar."""
import io, json, tarfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]
ARMS = R / "colab_fasteval" / "arms_h3l"
ARM_CONC = {"H3P_parallel": 4, "H3P2_parallel": 4}
TASKS = ["rich_3105", "rich_4070", "fastapi_14492", "rich_3480", "fastapi_14794", "fastapi_11194", "fastapi_14873",
         "fastapi_5624", "fastapi_14616", "rich_3777", "fastapi_14458",            # crash-heavy (crash rate >= 0.25)
         "rich_3518", "rich_2943", "rich_3506", "rich_2725", "fastapi_14463", "fastapi_9753", "rich_4077",
         "fastapi_9555", "fastapi_9425", "rich_3067", "fastapi_14851"]              # coin-flip failures
with tarfile.open(R / "colab_fasteval" / "_hyb3_ab_inputs.tar") as t:
    base = {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile() and not m.name.startswith("arms/")}
ids39 = json.loads(base["ab_tasks.json"])
assert set(TASKS) <= set(ids39) and len(TASKS) == len(set(TASKS)) == 22
def add(tar, name, data):
    info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))
with tarfile.open(R / "colab_fasteval" / "_h3p2_target_inputs.tar", "w") as tar:
    add(tar, "ab_tasks.json", json.dumps(TASKS).encode())
    add(tar, "tasks.jsonl", base["tasks.jsonl"]); add(tar, "task_rates.json", base["task_rates.json"])
    add(tar, "gpu_ab_run.py", (R / "colab_fasteval/gpu_ab_run.py").read_bytes())
    add(tar, "arm_conc.json", json.dumps(ARM_CONC).encode())
    n = 0
    for arm in ARM_CONC:
        for p in sorted((ARMS / arm).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                add(tar, "arms/" + p.relative_to(ARMS).as_posix(), p.read_bytes()); n += 1
print("_h3p2_target_inputs.tar", len(TASKS), "tasks,", n, "arm files,", ARM_CONC)
