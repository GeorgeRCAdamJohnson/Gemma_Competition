"""Local live view of a running Colab A/B from its Drive live.json (written every 20 s by gpu_ab_run).
Prints every pass: done/of, solved vs historical expectation, and a per-round head-to-head; then an early-stop readout.
usage: python colab_fasteval/_ab_live.py <RUN_TAG> [<RUN_TAG> ...]   (several tags = pooled, e.g. VM a and VM b)"""
import json, math, sys
from pathlib import Path
D = Path(r"G:\My Drive\gemma_fasteval\ab_runs")
passes = []
for tag in sys.argv[1:]:
    p = D / tag / "live.json"
    if not p.exists():
        print(f"{tag}: no live.json yet")
        continue
    live = json.loads(p.read_text())
    for k, v in live["passes"].items():
        passes.append(dict(v, tag=tag))
if not passes:
    sys.exit()
arms = sorted({p["arm"] for p in passes})
print(f"{'tag':28s} {'round':>5s} {'arm':12s} {'done':>9s} {'solved':>6s} {'expected':>8s} {'diff':>5s}")
for p in sorted(passes, key=lambda p: (p["tag"], p["round"], p["arm"])):
    print(f"{p['tag'][-28:]:28s} {p['round']:5d} {p['arm']:12s} {p['done']:4d}/{p['of']:<4d} {p['solved']:6d} "
          f"{p['expected']:8.1f} {p['solved'] - p['expected']:+5.1f}")
# head-to-head on tasks both arms finished in the same round
h = {a: 0 for a in arms}; n = 0; only = {a: [] for a in arms}
by = {}
for p in passes:
    by.setdefault((p["tag"], p["round"]), {})[p["arm"]] = p["tasks"]
for (tag, rnd), t in by.items():
    if len(t) < 2:
        continue
    a, b = arms[0], arms[1]
    for tid in set(t[a]) & set(t[b]):
        n += 1
        h[a] += t[a][tid]["ok"]; h[b] += t[b][tid]["ok"]
        if t[a][tid]["ok"] != t[b][tid]["ok"]:
            only[a if t[a][tid]["ok"] else b].append(f"r{rnd}:{tid}")
if n:
    a, b = arms[0], arms[1]
    print(f"\nPAIRED (same task, same round): {n} pairs | {a} {h[a]} vs {b} {h[b]} | per 39 tasks: "
          f"{39 * (h[b] - h[a]) / n:+.2f} ({b} - {a})")
    print(f"  only {a}: {only[a]}")
    print(f"  only {b}: {only[b]}")
    k = len(only[a]) + len(only[b])
    if k:  # sign test on discordant pairs
        x = len(only[b])
        z = (x - k / 2) / math.sqrt(k / 4)
        print(f"  discordant {k}: {b} wins {x}, z {z:+.2f}  (stop early if z <= -1.5 after >= 2 rounds)")
cap = {a: [0, 0] for a in arms}
for p in passes:
    for v in p["tasks"].values():
        cap[p["arm"]][1] += 1; cap[p["arm"]][0] += v["dur"] >= 870
print("tasks at the 15-min cap:", {a: f"{c}/{t}" for a, (c, t) in cap.items()})
