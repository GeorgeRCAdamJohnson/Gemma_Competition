import json
import re
from pathlib import Path

config = json.loads(Path("/content/launch.json").read_text())
tag = config.get("tag", "")
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", tag):
    raise SystemExit("OUTPUT TAG REFUSED: tag is not path-safe")

output = Path("/content/drive/MyDrive/gemma_fasteval/ab_runs") / tag
if output.exists() and (not output.is_dir() or any(output.iterdir())):
    raise SystemExit(
        "OUTPUT TAG REFUSED: {} already exists and will not be overwritten. "
        "Choose a new tag or use an explicit resume workflow.".format(output)
    )
print("OUTPUT TAG AVAILABLE:", output)
