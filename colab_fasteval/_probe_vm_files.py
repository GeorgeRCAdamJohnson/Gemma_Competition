# Runs ON a GPU VM: which chain steps are done (uploads, Drive mount, prep, driver).
import os
from pathlib import Path
for f in ("/content/ab_inputs.tar", "/content/launch.json", "/content/gpu_prep_ab.py", "/content/_keepalive_auto.py",
          "/content/prep.log", "/content/prep.done", "/content/ab.pid"):
    print(f, os.path.exists(f), os.path.getsize(f) if os.path.exists(f) else "")
print("drive mounted:", os.path.ismount("/content/drive"), "| MyDrive:", Path("/content/drive/MyDrive").exists())
if Path("/content/launch.json").exists():
    print(Path("/content/launch.json").read_text().replace("\n", " ")[:300])
