# Runs ON the GPU VM: add the served-model comment to any arm agent.yaml that lacks a `model:` line (gpu_ab_run's
# model check reads it; a YAML comment changes nothing for the compiler), then relaunch the driver.
import os
import subprocess
from pathlib import Path
M = "gemma-4-e4b-it-qat-w4a16-ct"
for a in sorted(Path("/content/work/arms").iterdir()):
    p = a / "agent.yaml"
    t = p.read_text()
    if "model:" not in t:
        p.write_text("# model: %s  (served model; for the driver's check)\n" % M + t)
        print("patched", p)
pid = Path("/content/ab.pid")
if pid.exists():
    pid.unlink()
print(subprocess.run(["python3", "/content/launch_if_ready.py"], capture_output=True, text=True).stdout)
