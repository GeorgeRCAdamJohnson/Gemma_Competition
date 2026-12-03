"""Read comfyops/e4b-h3p-solvable-r20: H3P x 14 rounds on the 49 E4B-solvable tasks, scorer-like sandbox, 6 tasks/lane."""
import json, glob, math, csv
from collections import defaultdict
from pathlib import Path
B = Path(r"Outputs\_kag_e4b-h3p-solvable-r20\ab")
per = defaultdict(list); rounds = {}; crash = defaultdict(int); empty = defaultdict(int); dur = []; cap = 0
for f in B.glob("gpu*/H3P_parallel/round_*/task_results.jsonl"):
    rnd = int(f.parent.name.split("_")[1]); s = 0
    for l in f.read_text().splitlines():
        if not l.strip():
            continue
        r = json.loads(l); ok = str(r["resolved"]) == "True"; s += ok
        per[r["instance_id"]].append(ok)
        err = str(r.get("error") or "")
        if "TaskGroup" in err:
            crash[r["instance_id"]] += 1; empty[r["instance_id"]] += int(float(r.get("agent_patch_size") or 0)) == 0
        d = float(r.get("duration_seconds") or 0); dur.append(d); cap += d >= 890
    rounds[rnd] = s
vals = [rounds[k] for k in sorted(rounds)]
m = sum(vals) / len(vals); sd = (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5
print(f"rounds {len(vals)}: solved per round {vals}")
print(f"   mean {m:.2f} / 49 ({100 * m / 49:.1f}%), sd {sd:.2f}, range {min(vals)}-{max(vals)}")
n = sum(len(v) for v in per.values())
print(f"   attempts {n}; TaskGroup crashes {sum(crash.values())} ({100 * sum(crash.values()) / n:.1f}%), empty {sum(empty.values())}; "
      f"15-min cap {cap}; mean {sum(dur) / len(dur):.0f} s")
# single-attempt reference: old-env rates for gradable tasks, scorer-like C outcome otherwise
rates = json.load(open(r"Outputs\_db_flip_rates.json"))["e4b"]
ours = {r["iid"]: r for r in csv.DictReader(open(r"Outputs\_ext_evalkit\kaggle\gold_check_results.csv"))}
sl = {}
for f in Path(r"Outputs\_kag_e4b-scorerlike129-a\x\ab").glob("gpu*/C_v11/round_*/task_results.jsonl"):
    for l in f.read_text().splitlines():
        if l.strip():
            r = json.loads(l); sl[r["instance_id"]] = str(r["resolved"]) == "True"
rows = []
for t, v in per.items():
    s, nn = rates.get(t, [0, 0])
    single = s / nn if ours[t]["plain"] == "True" and nn >= 10 else None
    rows.append((sum(v) / len(v), t, sum(v), len(v), single, crash[t]))
rows.sort(reverse=True)
print(f"\n{'task':16s} {'H3P':>9s} {'rate':>5s} {'single (old env)':>16s} {'crashes':>7s}")
for p, t, s, nn, single, c in rows:
    print(f"{t:16s} {s:3d}/{nn:<3d}   {p:5.2f} {('%.2f' % single) if single is not None else '  n/a (env)':>16s} {c:7d}")
both = [(p, single) for p, t, s, nn, single, c in rows if single is not None]
print(f"\non {len(both)} tasks with an old-env single-attempt rate: H3P mean {sum(p for p, _ in both) / len(both):.3f} vs "
      f"single {sum(s for _, s in both) / len(both):.3f} (x{sum(p for p, _ in both) / max(sum(s for _, s in both), 1e-9):.2f})")
for lo, hi, name in ((0, 0.15, "rare"), (0.15, 0.6, "coin"), (0.6, 1.01, "usual+")):
    sel = [(p, s) for p, s in both if lo <= s < hi]
    if sel:
        print(f"   {name:7s} {len(sel):2d} tasks: H3P {sum(p for p, _ in sel) / len(sel):.3f} vs single {sum(s for _, s in sel) / len(sel):.3f}")
tiers = {"always (>=0.9)": 0, "usual (0.6-0.9)": 0, "coin (0.15-0.6)": 0, "rare (<0.15)": 0, "never in 14": 0}
for p, *_ in rows:
    tiers["never in 14" if p == 0 else "rare (<0.15)" if p < .15 else "coin (0.15-0.6)" if p < .6 else "usual (0.6-0.9)" if p < .9 else "always (>=0.9)"] += 1
print("\nH3P per-task rate tiers:", tiers)
