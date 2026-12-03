import json, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, ".")
from kaggle_pkg.tool_lora_runner import verified_solve
best = []
for k in ("e4b-v11-ep2-ab-r10-a", "e4b-v11-ep2-ab-r10-b", "e4b-v11-ep3-ab-r10-c", "e4b-v11-ep4-ab-r10-e",
          "e4b-v11-lora-ab-r10-a", "e4b-v11-lora-ab-r10-b"):
    p = Path(f"Outputs/{k}/results/lora_progress.json")
    if not p.exists():
        print("missing", k); continue
    d = json.loads(p.read_text())
    recs = [x for g in (d["tasks"] if isinstance(d, dict) else d) for x in (g if isinstance(g, list) else [g])]
    tally = defaultdict(lambda: [0, 0])
    for r in recs:
        if str(r.get("status", "")).startswith("not_started"):
            continue
        key = (r["arm"], r.get("round"))
        tally[key][1] += 1
        tally[key][0] += bool(verified_solve(r, arm="base" if r["arm"] == "control" else "adapter"))
    full = {kk: v for kk, v in tally.items() if v[1] >= 39}
    m = max(full.items(), key=lambda kv: kv[1][0]) if full else None
    print(k, "passes", len(full), "max", m, "mean", round(sum(v[0] for v in full.values()) / max(len(full), 1), 2))
    best += [(v[0], k, kk) for kk, v in full.items()]
best.sort(reverse=True); print("top:", best[:6])
