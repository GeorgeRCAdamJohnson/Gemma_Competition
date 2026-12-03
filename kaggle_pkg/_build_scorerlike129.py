"""Kaggle 4xL4 validation run in a SCORER-LIKE sandbox (zbigniewkirchner's clean per-task venv; colab_fasteval/
scorerlike_eval.py): all 129 public tasks, one attempt per task per arm, arms C_v11 (v1.1 no-LoRA, 15-min cap, the
submitted single-attempt pack) and H3P_parallel (submitted best-of-3). The 129 tasks are split over the 4 GPU lanes
(about 32 each); lane g is labelled round g+1, so pairs are task-matched within a lane. Driver gpu_ab_run.py with
AB_TASK_FILE / AB_EVAL_WRAPPER; per-arm concurrency C 12, H3P 4.
usage: python -m kaggle_pkg._build_scorerlike129 [--deadline-h 1.9]
"""
import argparse, base64, gzip, hashlib, io, json, tarfile
from pathlib import Path
from kaggle_pkg._build_hyb3_kaggle_ab import TEMPLATE, cell, src, arm_hash
ROOT = Path(__file__).resolve().parents[1]
ARMS = {"C_v11": ROOT / "colab_fasteval" / "arms_hyb" / "C_v11", "H3P_parallel": ROOT / "colab_fasteval" / "arms_h3l" / "H3P_parallel"}
TESTED = {"C_v11": "c45948e6c140", "H3P_parallel": "ceb76ab9da9a"}

STAGE = r'''
import base64, gzip, hashlib, io, json, os, shutil, sys, tarfile
from pathlib import Path
WORK = Path("/kaggle/working/work")
bundle = gzip.decompress(base64.b64decode("__B64__"))
assert hashlib.sha256(bundle).hexdigest() == "__SHA__"
WORK.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(bundle)) as archive:
    archive.extractall(WORK, filter="data")
COMP = [p.parent for p in Path("/kaggle/input").rglob("tasks.jsonl") if (p.parent / "wheels").is_dir() and (p.parent / "snapshots").is_dir()]
assert len(COMP) == 1, COMP
COMP = COMP[0]
shutil.copy(COMP / "tasks.jsonl", WORK / "tasks.jsonl")
ALL = [json.loads(l)["instance_id"] for l in (WORK / "tasks.jsonl").read_text().splitlines() if l.strip()]
SNAPS = COMP / "snapshots"
assert all((SNAPS / (t + ".tgz")).is_file() for t in ALL), "snapshot missing"
order = sorted(ALL)                       # interleave so every lane gets each repo
for g in range(4):
    (WORK / f"lane_{g}.json").write_text(json.dumps(order[g::4]))
assert list(Path("/kaggle/input").rglob("cpython-3.13-linux.tgz.bin")), "Local Eval Pythons dataset missing"
assert list(Path("/kaggle/input").rglob("inline_snapshot-*.whl")), "Local Eval Wheels dataset missing"
models = [p for p in Path("/kaggle/input/models/google/gemma-4").rglob("config.json")
          if p.parent.name == "2" and p.parent.parent.name == "gemma-4-e4b-it-qat-w4a16-ct"]
assert len(models) == 1, models
MODEL_PATH = models[0].parent
print("INPUTS_OK", len(ALL), "tasks | lanes", [len(order[g::4]) for g in range(4)], "| comp", COMP, "| model", MODEL_PATH, flush=True)
'''

RUN = r'''
import json, os, subprocess, sys, threading, time
from pathlib import Path
DEADLINE_H = __DEADLINE_H__
OUTROOT = Path("/kaggle/working/ab")
procs = []
def pump(g, p, logf):
    with open(logf, "w") as fh:
        for line in p.stdout:
            fh.write(line); fh.flush()
            if (line.startswith("[") and "m]" in line[:12]) or line.startswith(("Traceback", "RuntimeError", "AssertionError",
                                                                                 "ValueError", "scorer")):
                print(f"[gpu{g}] {line.rstrip()}", flush=True)
for g in range(4):
    env = dict(os.environ, AB_WORK=str(WORK), AB_SNAPS=str(SNAPS), AB_MODEL=str(MODEL_PATH), AB_GPU=str(g),
               AB_PORT=str(8000 + g), AB_ROUND_FROM=str(g + 1), AB_OUT=str(OUTROOT / f"gpu{g}"),
               AB_DRIVE_ROOT=f"/tmp/ab_mirror/gpu{g}", AB_TAG="e4b_scorerlike129", AB_CONC="4", AB_UTIL="0.85",
               AB_TASK_FILE=f"lane_{g}.json", AB_EVAL_WRAPPER=str(WORK / "scorerlike_eval.py"))
    p = subprocess.Popen([sys.executable, "-u", str(WORK / "gpu_ab_run.py"), str(g + 1), str(DEADLINE_H)],
                         env=env, cwd=str(WORK), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=pump, args=(g, p, f"/kaggle/working/driver_gpu{g}.log"), daemon=True).start()
    procs.append(p)
    print(f"driver gpu{g}: round {g + 1}, tasks lane_{g}.json", flush=True)
    time.sleep(20)
t0 = time.time()
while any(p.poll() is None for p in procs):
    time.sleep(60)
    if time.time() - t0 > (DEADLINE_H + 1.0) * 3600:
        print("NOTEBOOK HARD STOP", flush=True)
        for p in procs:
            p.kill()
        break
print("driver exit codes", [p.poll() for p in procs], flush=True)
rows = {}
for g in range(4):
    f = OUTROOT / f"gpu{g}" / "progress.json"
    if f.exists():
        for ps in json.loads(f.read_text())["passes"]:
            for r in ps["rows"]:
                rows[(ps["arm"], r["id"])] = r["resolved"]
from collections import Counter
summary = {}
for arm in ("C_v11", "H3P_parallel"):
    got = {t: v for (a, t), v in rows.items() if a == arm}
    by_repo = Counter(t.split("_")[0] for t, v in got.items() if v)
    summary[arm] = {"done": len(got), "solved": sum(got.values()), "by_repo": dict(by_repo)}
both = [t for (a, t) in rows if a == "C_v11" and ("H3P_parallel", t) in rows]
summary["paired"] = {"n": len(both), "C": sum(rows[("C_v11", t)] for t in both), "H3P": sum(rows[("H3P_parallel", t)] for t in both),
                     "only_C": sum(rows[("C_v11", t)] and not rows[("H3P_parallel", t)] for t in both),
                     "only_H3P": sum(rows[("H3P_parallel", t)] and not rows[("C_v11", t)] for t in both)}
Path("/kaggle/working/scorerlike129_summary.json").write_text(json.dumps({"summary": summary, "rows": {f"{a}|{t}": v for (a, t), v in rows.items()}}, indent=1))
print("SUMMARY", json.dumps(summary), flush=True)
'''


def build(deadline_h):
    files = {"gpu_ab_run.py": (ROOT / "colab_fasteval" / "gpu_ab_run.py").read_bytes(),
             "scorerlike_eval.py": (ROOT / "colab_fasteval" / "scorerlike_eval.py").read_bytes(),
             "arm_conc.json": json.dumps({"C_v11": 12, "H3P_parallel": 4}).encode()}
    with tarfile.open(ROOT / "colab_fasteval" / "_hyb3_ab_inputs.tar") as t:
        files["task_rates.json"] = t.extractfile("task_rates.json").read()
    for arm, d in ARMS.items():
        for p in sorted(d.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                files[f"arms/{arm}/" + p.relative_to(d).as_posix()] = p.read_bytes()
        h = arm_hash(files, arm)
        assert h[0] == TESTED[arm], (arm, h)
        print(arm, h)
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
    raw = stream.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    tnb = json.loads((TEMPLATE / "e4b-v11-ep4-ab-r10-e.ipynb").read_text(encoding="utf-8"))
    name = "e4b-scorerlike129-a"
    nb = dict(tnb, cells=[
        cell("# E4B validation in a scorer-like sandbox: all 129 public tasks, C_v11 vs H3P_parallel\n"
             "Sandbox: zbigniewkirchner's clean per-task venv (gold passes 127/129).\n", "markdown"),
        cell(src(tnb["cells"][1])), cell(src(tnb["cells"][2])),
        cell(STAGE.replace("__B64__", base64.b64encode(gzip.compress(raw, mtime=0)).decode()).replace("__SHA__", sha)),
        cell(RUN.replace("__DEADLINE_H__", str(deadline_h)))])
    meta = json.loads((TEMPLATE / "kernel-metadata.json").read_text())
    meta.update(id=f"comfyops/{name}", title="E4B Scorerlike129 A", code_file=f"{name}.ipynb",
                dataset_sources=["metric/gemma-4-developer-agent-wheelhouse", "zbigniewkirchner/gemma-4-agent-local-eval-pythons",
                                 "zbigniewkirchner/gemma-4-agent-local-eval-wheels"])
    dest = ROOT / "Outputs" / f"{name}-package"
    dest.mkdir(exist_ok=False)
    (dest / meta["code_file"]).write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (dest / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(dest, "| bundle", sha[:12])
    return dest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--deadline-h", type=float, default=1.9)
    build(ap.parse_args().deadline_h)
