# Runs ON the GPU VM: one-line status for the watcher, plus pass results.
import json, os, subprocess
from pathlib import Path
pid = Path("/content/ab.pid")
running = pid.exists() and os.path.exists(f"/proc/{pid.read_text().strip()}")
passes = []
pp = Path("/content/ab/progress.json")
if pp.exists():
    passes = [f"{p['arm']}:{p['solved']}/{p['n']}:{p['seconds']//60}m" for p in json.loads(pp.read_text())["passes"]]
last = Path("/content/ab.log").read_text(errors="replace").splitlines()[-1][:120] if Path("/content/ab.log").exists() else ""
print(f"STATUS prep_done={Path('/content/prep.done').exists()} driver={'running' if running else 'stopped'} "
      f"all_done={Path('/content/ab/ALL_DONE').exists()} passes={passes} last={last!r}")
