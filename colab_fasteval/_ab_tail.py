# Runs ON the GPU VM (via colab_mcp exec): per-task results of every pass so far, read straight from each pass's
# task_results.jsonl (appended per task, so it works mid-pass and with the old driver), plus a running head-to-head.
import json
from pathlib import Path
OUT = Path("/content/ab")
rates = {}
rf = Path("/content/work/task_rates.json")
if rf.exists():
    rates = json.loads(rf.read_text())
res = {}
for f in sorted(OUT.glob("*/round_*/task_results.jsonl")):
    arm, rnd = f.parts[-3], int(f.parts[-2].split("_")[1])
    rows = [json.loads(l) for l in f.read_text(errors="replace").splitlines() if l.strip()]
    res[(rnd, arm)] = {r["instance_id"]: r for r in rows}
    s = sum(bool(r.get("resolved")) for r in rows)
    e = sum(rates.get(r["instance_id"], 0) for r in rows)
    print(f"r{rnd} {arm:12s} done {len(rows):2d} solved {s:2d}" + (f" (expected {e:.1f})" if rates else ""))
    for r in rows:
        err = str(r.get("error") or "")[:50]
        print(f"    {r['instance_id']:16s} {'SOLVED' if r.get('resolved') else 'failed'} {round(r.get('duration_seconds') or 0):4d}s "
              f"calls {r.get('tool_calls')} patch {r.get('agent_patch_size')} {err}")
pairs = {}
for (rnd, arm), d in res.items():
    pairs.setdefault(rnd, {})[arm] = d
for rnd, arms in sorted(pairs.items()):
    if len(arms) == 2:
        (a, da), (b, db) = sorted(arms.items())
        both = set(da) & set(db)
        print(f"r{rnd} paired {len(both)}: {a} {sum(bool(da[t].get('resolved')) for t in both)} vs "
              f"{b} {sum(bool(db[t].get('resolved')) for t in both)}")
