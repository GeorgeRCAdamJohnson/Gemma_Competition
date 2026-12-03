"""Kaggle 4xL4 copy of the Colab H3 A/B (C_v11 vs H3_parallel, 39 tasks, per-arm concurrency C 12 / H3 4).
Runs colab_fasteval/gpu_ab_run.py unchanged in logic: one driver per GPU (TP1, own vLLM server, port 8000+g), each
driver runs ROUNDS_PER_GPU rounds of both arms. Round labels start at --first-round so they pool with the Colab run
(e4b_hyb3_ab2_e_20261130 uses rounds 1-4). Inputs = colab_fasteval/_hyb3_ab_inputs.tar with the patched driver.
usage: python -m kaggle_pkg._build_hyb3_kaggle_ab --rounds-per-gpu 2 --first-round 5 --deadline-h 3.0
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "Outputs" / "e4b-v11-ep4-ab-r10-e-package"


def src(cell):
    return "".join(cell["source"])


def cell(code, kind="code"):
    c = {"cell_type": kind, "metadata": {}, "source": code.splitlines(keepends=True)}
    if kind == "code":
        c.update(execution_count=None, outputs=[])
    return c


def arm_hash(files, arm):
    pre = f"arms/{arm}/"
    h = {n[len(pre):]: hashlib.sha256(v).hexdigest() for n, v in sorted(files.items()) if n.startswith(pre)}
    return hashlib.sha256(json.dumps(h, sort_keys=True).encode()).hexdigest()[:12], len(h)


def disk_arm_hash(arm, arms_dir="arms_hyb"):
    d = ROOT / "colab_fasteval" / arms_dir / arm
    files = {f"arms/{arm}/" + p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts}
    return arm_hash(files, arm)


STAGE = r'''
import base64, gzip, hashlib, io, json, os, sys, tarfile
from pathlib import Path
WORK = Path("/kaggle/working/work")
bundle = gzip.decompress(base64.b64decode("__B64__"))
assert hashlib.sha256(bundle).hexdigest() == "__SHA__"
WORK.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(bundle)) as archive:
    archive.extractall(WORK, filter="data")
TASK_IDS = json.loads((WORK / "ab_tasks.json").read_text())
assert len(TASK_IDS) == len(set(TASK_IDS)) >= 1 and sorted(p.name for p in (WORK / "arms").iterdir()) == __ARMS__
SNAPS = None
# pin our own snapshot dataset first (e4b-h3p-ab-kaggle-a picked up the competition mount instead)
_cands = sorted(Path("/kaggle/input").rglob(TASK_IDS[0] + ".tgz"), key=lambda p: "gemma129-snapshots" not in str(p))
for candidate in _cands:
    if all((candidate.parent / (t + ".tgz")).is_file() for t in TASK_IDS):
        SNAPS = candidate.parent
        break
if SNAPS is None:
    archives = sorted(Path("/kaggle/input").rglob("snapshots.tar"))
    assert len(archives) == 1, ("Snapshots missing or ambiguous", archives)
    SNAPS = Path("/tmp/hyb3_snaps")
    SNAPS.mkdir(exist_ok=True)
    with tarfile.open(archives[0]) as archive:
        archive.extractall(SNAPS, filter="data")
assert all((SNAPS / (t + ".tgz")).is_file() for t in TASK_IDS)
models = [p for p in Path("/kaggle/input/models/google/gemma-4").rglob("config.json")
          if p.parent.name == "2" and p.parent.parent.name == "gemma-4-e4b-it-qat-w4a16-ct"]
assert len(models) == 1, ("E4B version 2 model missing or ambiguous", models)
MODEL_PATH = models[0].parent
print("INPUTS_OK tasks", len(TASK_IDS), "| snaps", SNAPS, "| model", MODEL_PATH,
      "| arm_conc", (WORK / "arm_conc.json").read_text(), flush=True)
'''

RUN = r'''
import json, os, subprocess, sys, threading, time
from pathlib import Path
TAG, FIRST, PER_GPU, DEADLINE_H = "__TAG__", __FIRST__, __PER_GPU__, __DEADLINE_H__
ARM_A, ARM_B = "__ARM_A__", "__ARM_B__"  # paired summary: B - A
OUTROOT = Path("/kaggle/working/ab")
procs = []
def pump(g, p, logf):
    with open(logf, "w") as fh:
        for line in p.stdout:
            fh.write(line); fh.flush()
            if (line.startswith("[") and "m]" in line[:12]) or line.startswith(("Traceback", "RuntimeError",
                                                                                 "AssertionError", "ValueError")):
                print(f"[gpu{g}] {line.rstrip()}", flush=True)
for g in range(4):
    lo = FIRST + g * PER_GPU
    env = dict(os.environ, AB_WORK=str(WORK), AB_SNAPS=str(SNAPS), AB_MODEL=str(MODEL_PATH), AB_GPU=str(g),
               AB_PORT=str(8000 + g), AB_ROUND_FROM=str(lo), AB_OUT=str(OUTROOT / f"gpu{g}"),
               AB_DRIVE_ROOT=f"/tmp/ab_mirror/gpu{g}", AB_TAG=TAG, AB_CONC="4", AB_UTIL="0.85")
    p = subprocess.Popen([sys.executable, "-u", str(WORK / "gpu_ab_run.py"), str(lo + PER_GPU - 1), str(DEADLINE_H)],
                         env=env, cwd=str(WORK), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=pump, args=(g, p, f"/kaggle/working/driver_gpu{g}.log"), daemon=True).start()
    procs.append(p)
    print(f"driver gpu{g}: rounds {lo}..{lo + PER_GPU - 1}", flush=True)
    time.sleep(20)  # stagger vLLM boots
t0 = time.time()
while any(p.poll() is None for p in procs):
    time.sleep(60)
    if time.time() - t0 > (DEADLINE_H + 1.0) * 3600:
        print("NOTEBOOK HARD STOP", flush=True)
        for p in procs:
            p.kill()
        break
print("driver exit codes", [p.poll() for p in procs], flush=True)
# pooled paired summary over every GPU
passes = []
for g in range(4):
    f = OUTROOT / f"gpu{g}" / "progress.json"
    if f.exists():
        passes += json.loads(f.read_text())["passes"]
by = {(p["round"], p["arm"]): {r["id"]: r["resolved"] for r in p["rows"]} for p in passes}
rounds = sorted({r for r, _ in by if (r, ARM_A) in by and (r, ARM_B) in by})
c = h = oc = oh = n = 0
for r in rounds:
    for t, ok in by[(r, ARM_A)].items():
        if t in by[(r, ARM_B)]:
            n += 1; a, b = ok, by[(r, ARM_B)][t]
            c += a; h += b; oc += a and not b; oh += b and not a
summary = {"tag": TAG, "rounds_complete": rounds, "pairs": n, ARM_A: c, ARM_B: h, "only_A": oc, "only_B": oh,
           "per39": round(39 * (h - c) / n, 2) if n else None,
           "z": round((oh - oc) / (oh + oc) ** 0.5, 2) if oh + oc else None,
           "passes": [{k: p[k] for k in ("round", "arm", "solved", "n", "seconds", "rc")} for p in passes]}
Path("/kaggle/working/hyb3_kaggle_summary.json").write_text(json.dumps(summary, indent=1))
print("SUMMARY", json.dumps(summary), flush=True)
'''


def build(rounds_per_gpu, first_round, deadline_h, tag, inputs="_hyb3_ab_inputs.tar", arms_dir="arms_hyb",
          arms=("C_v11", "H3_parallel"), prefix="e4b-hyb3-ab-kaggle"):
    with tarfile.open(ROOT / "colab_fasteval" / inputs) as t:
        files = {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}
    for arm in arms:
        assert arm_hash(files, arm) == disk_arm_hash(arm, arms_dir), f"{arm} in the tar differs from {arms_dir} on disk"
        print(arm, "arm hash", arm_hash(files, arm))
    files["gpu_ab_run.py"] = (ROOT / "colab_fasteval" / "gpu_ab_run.py").read_bytes()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, contents in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(contents)
            info.mode = 0o755 if name.endswith((".py", ".sh")) else 0o644
            archive.addfile(info, io.BytesIO(contents))
    raw = stream.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    b64 = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
    tnb = json.loads((TEMPLATE / "e4b-v11-ep4-ab-r10-e.ipynb").read_text(encoding="utf-8"))
    name = f"{prefix}-{tag}"
    nb = dict(tnb, cells=[
        cell(f"# E4B A/B {arms[0]} vs {arms[1]} ({tag})\n39 tasks, {rounds_per_gpu} rounds per GPU x 4 GPUs, "
             f"round labels {first_round}..{first_round + 4 * rounds_per_gpu - 1}.\n", "markdown"),
        cell(src(tnb["cells"][1])),
        cell(src(tnb["cells"][2])),
        cell(STAGE.replace("__B64__", b64).replace("__SHA__", sha).replace("__ARMS__", repr(sorted(arms)))),
        cell(RUN.replace("__TAG__", f"{prefix.replace('-', '_')}_{tag}").replace("__FIRST__", str(first_round))
             .replace("__PER_GPU__", str(rounds_per_gpu)).replace("__DEADLINE_H__", str(deadline_h))
             .replace("__ARM_A__", arms[0]).replace("__ARM_B__", arms[1])),
    ])
    meta = json.loads((TEMPLATE / "kernel-metadata.json").read_text())
    meta.update(id=f"comfyops/{name}", title=name.replace("-", " ").title().replace("Hyb3", "Hyb3"),
                code_file=f"{name}.ipynb",
                dataset_sources=["metric/gemma-4-developer-agent-wheelhouse", "comfyops/gemma129-snapshots"])
    dest = ROOT / "Outputs" / f"{name}-package"
    dest.mkdir(exist_ok=False)
    (dest / meta["code_file"]).write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (dest / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(dest, "| bundle sha", sha[:12], "| notebook KB", round(len(json.dumps(nb)) / 1024))
    return dest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rounds-per-gpu", type=int, default=2)
    ap.add_argument("--first-round", type=int, default=5)
    ap.add_argument("--deadline-h", type=float, default=3.0)
    ap.add_argument("--tag", default="a")
    ap.add_argument("--inputs", default="_hyb3_ab_inputs.tar")
    ap.add_argument("--arms-dir", default="arms_hyb")
    ap.add_argument("--arms", default="C_v11,H3_parallel", help="A,B (summary reports B - A)")
    ap.add_argument("--prefix", default="e4b-hyb3-ab-kaggle")
    a = ap.parse_args()
    build(a.rounds_per_gpu, a.first_round, a.deadline_h, a.tag, a.inputs, a.arms_dir, tuple(a.arms.split(",")), a.prefix)
