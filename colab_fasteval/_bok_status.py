# Runs ON the GPU VM: prep state, driver state, last log lines, pass results so far.
import json, os, subprocess
from pathlib import Path
def tail(p, n=8):
    p = Path(p)
    return "\n".join(p.read_text(errors="replace").splitlines()[-n:]) if p.exists() else f"(no {p})"
print("prep.done:", Path("/content/prep.done").exists())
print("--- prep.log\n" + tail("/content/prep.log", 12))
for log in ("/content/ab.log", "/content/launch_if_ready.log", "/content/driver.log"):
    if Path(log).exists():
        print(f"--- {log}\n" + tail(log, 15))
print("--- procs")
print(subprocess.run("ps aux | grep -E 'gpu_ab_run|swegemma|vllm' | grep -v grep | awk '{print $2, $11, $12, $13, $14}' | head -12",
                     shell=True, capture_output=True, text=True).stdout)
pp = Path("/content/ab/progress.json")
if pp.exists():
    for p in json.loads(pp.read_text())["passes"]:
        print("PASS", p["round"], p["arm"], f"{p['solved']}/{p['n']}", f"{p['seconds']/60:.1f} min", "rc", p["rc"])
for arm in ("C_v11", "K3_parallel", "K5_parallel"):
    d = Path(f"/content/ab/{arm}/round_1")
    if d.exists():
        tr = list(d.rglob("trace_*.json"))
        print(arm, "traces so far", len(tr))
print(subprocess.run("nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader", shell=True,
                     capture_output=True, text=True).stdout)
