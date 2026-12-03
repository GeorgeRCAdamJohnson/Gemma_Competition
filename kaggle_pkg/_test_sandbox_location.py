"""WSL/Linux check: run_task gives the evaluator a TMPDIR on /tmp, records it, and removes it afterwards."""
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kaggle_pkg.memory_isolated_runner import run_task  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="sbx_test_"))
result_dir = work / "round_1" / "demo_task"
script = (
    "import os, json, pathlib; t = os.environ['TMPDIR']; pathlib.Path(t, 'ws').mkdir(); "
    f"pathlib.Path({str(result_dir)!r}, 'task_results.jsonl').write_text(json.dumps("
    "{'instance_id': 'demo_task', 'resolved': True, 'seen_tmpdir': t}) + '\\n')"
)
out = run_task([sys.executable, "-c", script], result_dir, {"PATH": "/usr/bin:/bin"}, "demo_task", 60,
               time.monotonic() + 120)
row = json.loads((result_dir / "task_results.jsonl").read_text())
loc = (result_dir / "sandbox_location.txt").read_text().strip()
print("status:", out.get("status"), "| evaluator TMPDIR:", row["seen_tmpdir"])
assert row["seen_tmpdir"] == loc and loc.startswith("/tmp/sandbox_round_1_demo_task_"), loc
assert not Path(loc).exists(), "sandbox not removed"
assert not (result_dir / "sandbox_tmp").exists()
print("SANDBOX_LOCATION_OK", loc)
