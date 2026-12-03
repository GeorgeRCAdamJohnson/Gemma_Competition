"""Kaggle 4xL4 repeat run in the scorer-like sandbox: H3P_parallel only, on the 49 public tasks E4B has solved at least once
(Outputs/_e4b_solvable.json: gold passes scorer-like and >= 1 graded E4B solve). Each GPU lane runs ROUNDS_PER_GPU full
passes over the 49 tasks (lane g = rounds g*R+1 .. g*R+R), 6 tasks at a time per lane (18 model streams; above the
validated 12 per lane, gpu-usage rule 3 -- watch overflow). Driver gpu_ab_run.py (+ dead-lane guard), wrapper
colab_fasteval/scorerlike_eval.py (scratch under /tmp). usage: python -m kaggle_pkg._build_h3p_solvable --rounds-per-gpu 5 --deadline-h 3.0
"""
import argparse, base64, gzip, hashlib, io, json, tarfile
from pathlib import Path
from kaggle_pkg._build_hyb3_kaggle_ab import TEMPLATE, cell, src, arm_hash
from kaggle_pkg._build_scorerlike129 import STAGE as STAGE129
ROOT = Path(__file__).resolve().parents[1]
ARM, ARM_DIR, TESTED = "H3P_parallel", ROOT / "colab_fasteval" / "arms_h3l" / "H3P_parallel", "ceb76ab9da9a"

STAGE = STAGE129.replace(
    'order = sorted(ALL)                       # interleave so every lane gets each repo\nfor g in range(4):\n    (WORK / f"lane_{g}.json").write_text(json.dumps(order[g::4]))',
    'SOLV = json.loads((WORK / "solvable.json").read_text())\nassert set(SOLV) <= set(ALL)\n(WORK / "lane_all.json").write_text(json.dumps(SOLV))')
STAGE = STAGE.replace('print("INPUTS_OK", len(ALL), "tasks | lanes", [len(order[g::4]) for g in range(4)],',
                      'print("INPUTS_OK", len(SOLV), "solvable tasks of", len(ALL), "|",')
assert "lane_all.json" in STAGE and "SOLV" in STAGE

RUN = r'''
import json, os, subprocess, sys, threading, time
from pathlib import Path
R, DEADLINE_H = __R__, __DEADLINE_H__
OUTROOT = Path("/kaggle/working/ab")
procs = []
def pump(g, p, logf):
    with open(logf, "w") as fh:
        for line in p.stdout:
            fh.write(line); fh.flush()
            if (line.startswith("[") and "m]" in line[:12]) or line.startswith(("Traceback", "RuntimeError", "AssertionError", "ValueError")):
                print(f"[gpu{g}] {line.rstrip()}", flush=True)
for g in range(4):
    lo = g * R + 1
    env = dict(os.environ, AB_WORK=str(WORK), AB_SNAPS=str(SNAPS), AB_MODEL=str(MODEL_PATH), AB_GPU=str(g),
               AB_PORT=str(8000 + g), AB_ROUND_FROM=str(lo), AB_OUT=str(OUTROOT / f"gpu{g}"),
               AB_DRIVE_ROOT=f"/tmp/ab_mirror/gpu{g}", AB_TAG="e4b_h3p_solvable", AB_CONC="6", AB_UTIL="0.85",
               AB_TASK_FILE="lane_all.json", AB_EVAL_WRAPPER=str(WORK / "scorerlike_eval.py"))
    p = subprocess.Popen([sys.executable, "-u", str(WORK / "gpu_ab_run.py"), str(lo + R - 1), str(DEADLINE_H)],
                         env=env, cwd=str(WORK), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=pump, args=(g, p, f"/kaggle/working/driver_gpu{g}.log"), daemon=True).start()
    procs.append(p)
    print(f"driver gpu{g}: rounds {lo}..{lo + R - 1}", flush=True)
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
from collections import defaultdict
per = defaultdict(lambda: [0, 0]); passes = []
for g in range(4):
    f = OUTROOT / f"gpu{g}" / "progress.json"
    if f.exists():
        for ps in json.loads(f.read_text())["passes"]:
            passes.append((ps["round"], ps["solved"], ps["n"]))
            for r in ps["rows"]:
                per[r["id"]][0] += r["resolved"]; per[r["id"]][1] += 1
summary = {"passes": sorted(passes), "solved_per_round": [s for _, s, _ in sorted(passes)],
           "per_task": {t: v for t, v in sorted(per.items())}}
Path("/kaggle/working/h3p_solvable_summary.json").write_text(json.dumps(summary, indent=1))
print("SUMMARY", json.dumps({"rounds": len(passes), "solved_per_round": summary["solved_per_round"]}), flush=True)
'''


def build(r, deadline_h):
    files = {"gpu_ab_run.py": (ROOT / "colab_fasteval" / "gpu_ab_run.py").read_bytes(),
             "scorerlike_eval.py": (ROOT / "colab_fasteval" / "scorerlike_eval.py").read_bytes(),
             "arm_conc.json": json.dumps({ARM: 6}).encode(),
             "solvable.json": (ROOT / "Outputs" / "_e4b_solvable.json").read_bytes()}
    assert b"/kaggle/working" not in files["scorerlike_eval.py"].split(b"COMP =")[1], "scratch must be under /tmp"
    with tarfile.open(ROOT / "colab_fasteval" / "_hyb3_ab_inputs.tar") as t:
        files["task_rates.json"] = t.extractfile("task_rates.json").read()
    for p in sorted(ARM_DIR.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            files[f"arms/{ARM}/" + p.relative_to(ARM_DIR).as_posix()] = p.read_bytes()
    assert arm_hash(files, ARM)[0] == TESTED, arm_hash(files, ARM)
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
    raw = stream.getvalue(); sha = hashlib.sha256(raw).hexdigest()
    tnb = json.loads((TEMPLATE / "e4b-v11-ep4-ab-r10-e.ipynb").read_text(encoding="utf-8"))
    name = "e4b-h3p-solvable-r20"
    stage = STAGE.replace("__B64__", base64.b64encode(gzip.compress(raw, mtime=0)).decode()).replace("__SHA__", sha)
    stage = stage.replace('sorted(p.name for p in (WORK / "arms").iterdir()) == __ARMS__', 'True')
    nb = dict(tnb, cells=[
        cell(f"# E4B H3P repeats on the 49 solvable public tasks, scorer-like sandbox ({4 * r} rounds, 6 tasks per lane)\n", "markdown"),
        cell(src(tnb["cells"][1])), cell(src(tnb["cells"][2])), cell(stage),
        cell(RUN.replace("__R__", str(r)).replace("__DEADLINE_H__", str(deadline_h)))])
    meta = json.loads((TEMPLATE / "kernel-metadata.json").read_text())
    meta.update(id=f"comfyops/{name}", title="E4B H3P Solvable R20", code_file=f"{name}.ipynb",
                dataset_sources=["metric/gemma-4-developer-agent-wheelhouse", "zbigniewkirchner/gemma-4-agent-local-eval-pythons",
                                 "zbigniewkirchner/gemma-4-agent-local-eval-wheels"])
    dest = ROOT / "Outputs" / f"{name}-package"
    dest.mkdir(exist_ok=False)
    (dest / meta["code_file"]).write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (dest / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(dest, "| bundle", sha[:12], "| tasks", len(json.loads(files["solvable.json"])))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rounds-per-gpu", type=int, default=5)
    ap.add_argument("--deadline-h", type=float, default=3.0)
    a = ap.parse_args()
    build(a.rounds_per_gpu, a.deadline_h)
