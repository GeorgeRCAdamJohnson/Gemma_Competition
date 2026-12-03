"""Push queued kernel packages when Kaggle's batch GPU session limit (2) frees a slot. Polls every 3 min.
usage: python kaggle_pkg/_push_when_slot.py <package dir> [<package dir> ...]"""
import subprocess, sys, time
from datetime import datetime, timezone

queue = list(sys.argv[1:])
t_end = time.time() + 10 * 3600
while queue and time.time() < t_end:
    pkg = queue[0]
    r = subprocess.run(["kaggle", "kernels", "push", "-p", pkg, "-t", "18000"], capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    now = datetime.now(timezone.utc).strftime("%H:%M")
    if "successfully pushed" in out:
        print(f"{now} UTC pushed {pkg}", flush=True)
        queue.pop(0)
        time.sleep(30)
        continue
    msg = next((l for l in out.splitlines() if "error" in l.lower()), out.strip()[-200:])
    print(f"{now} UTC waiting ({pkg}): {msg[:160]}", flush=True)
    if "session count" not in out:
        print("unexpected error; stopping", flush=True)
        break
    time.sleep(180)
print("queue empty" if not queue else f"stopped with queue {queue}", flush=True)
