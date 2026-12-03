"""Offline test of gpu_ab_run's live per-task monitor: extract _flush_live/_scan/run_pass_live from the driver source and
run them against a fake eval pass that appends 3 task results 3 s apart."""
import ast, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path
src = Path("colab_fasteval/gpu_ab_run.py").read_text()
tree = ast.parse(src)
code = "\n\n".join(ast.get_source_segment(src, n) for n in tree.body
                   if isinstance(n, ast.FunctionDef) and n.name in ("_flush_live", "_scan", "run_pass_live"))
tmp = Path(tempfile.mkdtemp())
lines = []
ns = dict(json=json, time=time, shutil=shutil, subprocess=subprocess, OUT=tmp, DRIVE_OUT=tmp / "drive", WORK=tmp,
          TASK_IDS=["t1", "t2", "t3"], RATES={"t1": 0.5, "t2": 0.9, "t3": 0.1},
          LIVE={"passes": {"1:C_v11": {"round": 1, "arm": "C_v11", "done": 1, "solved": 1, "expected": 0.5, "of": 3,
                                       "tasks": {"t1": {"ok": True, "dur": 1, "calls": 1, "patch": 1, "err": ""}}}}},
          log=lambda *a: lines.append(" ".join(map(str, a))))
exec(code, ns)
out = tmp / "pass"; out.mkdir()
fake = ("import json,time,sys\nrows=[('t1',False),('t2',True),('t3',False)]\n"
        "for t,ok in rows:\n    time.sleep(3)\n    open(sys.argv[1],'a').write(json.dumps({'instance_id':t,'resolved':ok,"
        "'duration_seconds':3,'tool_calls':5,'agent_patch_size':100,'error':'' if ok else 'x'})+'\\n')\n")
ns["time"] = time
import types
mod_time = types.SimpleNamespace(**{k: getattr(time, k) for k in ("time", "strftime")}, sleep=lambda s: time.sleep(min(s, 1)))
ns["time"] = mod_time
p = ns["run_pass_live"]([sys.executable, "-c", fake, str(out / "task_results.jsonl")], None, out, 1, "H3_parallel", time.time())
print("\n".join(lines))
live = json.loads((tmp / "drive" / "live.json").read_text())
h = live["passes"]["1:H3_parallel"]
ok = (h["done"] == 3 and h["solved"] == 1 and abs(h["expected"] - 1.5) < 1e-9 and len(lines) == 3
      and "other arm this round: OK" in lines[0] and p.returncode == 0)
print("ALL PASS" if ok else "FAIL", h["done"], h["solved"], h["expected"])
