"""Improvement levers from the H3/H3P A/B traces (Outputs/_kag_e4b-h3p-ab-kaggle-a), both arms, 4 rounds each.
(a) near-identical accepted diffs that split the vote; (b) solve rate by the chosen candidate's accept kind
(tests vs blind) and agreement; (c) misses on usual tasks (control rate >= 0.6) and their cause;
(d) what precedes a crash: largest observation sizes and the files read in the crashing branch."""
import json, re
from collections import Counter, defaultdict
from pathlib import Path
src = open("Outputs/_h3p_deep.py", encoding="utf-8").read().split('print("== solves by mechanism')[0]
ns = {}; exec(src, ns); passes = ns["passes"]; BASE = ns["BASE"]
solved = defaultdict(set)
for (a, r), P in passes.items():
    for t, x in P.items():
        if x["ok"] and x["patch"]:
            solved[t].add(x["patch"])
cand = lambda sel: [(int(b), v, k, int(sz)) for b, v, k, sz in re.findall(r"b(\d) (ACCEPTED|REJECTED|NONE) (\w+) (\d+)B", sel or "")]

print("== (a) tie-breaks where two ACCEPTED candidates are within 3 bytes (likely the same fix, not grouped)")
near = Counter()
for (a, r), P in passes.items():
    for t, x in P.items():
        if x.get("nacc", 0) >= 2 and x.get("agree", 0) < 2:
            acc = [c for c in cand(x["sel"]) if c[1] == "ACCEPTED" and c[3]]
            pairs = [(p, q) for i, p in enumerate(acc) for q in acc[i + 1:] if abs(p[3] - q[3]) <= 3]
            near["tie-breaks"] += 1
            if pairs:
                p, q = pairs[0]
                picked_in_pair = abs(x["patch"] - p[3]) <= 3
                near["with a near-identical pair"] += 1
                near["  pick was in the pair"] += picked_in_pair
                near["  solved"] += x["ok"]
                near["  pick NOT in pair, failed"] += (not picked_in_pair) and not x["ok"]
                if not picked_in_pair:
                    print(f"   {a[:4]} r{r} {t:16s} pair {p[3]}/{q[3]} B, picked {x['patch']} B -> {'OK' if x['ok'] else 'fail'}"
                          f"{'  (pair size solved elsewhere)' if any(abs(p[3] - g) <= 2 for g in solved[t]) else ''}")
for k, v in near.items():
    print(f"   {k:32s} {v}")

print("\n== (b) solve rate by the chosen candidate's kind and agreement")
tab = defaultdict(lambda: [0, 0])
for (a, r), P in passes.items():
    for t, x in P.items():
        if not x["sel"] or "nacc" not in x:
            continue
        m = re.search(r"SELECTED: branch (\d)|branch (\d) \(", x["sel"]) or re.match(r"branch (\d)", x["sel"])
        b = int(next(g for g in m.groups() if g)) if m else None
        kind = next((c[2] for c in cand(x["sel"]) if c[0] == b), "?")
        key = (kind, "agree>=2" if x.get("agree", 0) >= 2 else "no agreement")
        tab[key][0] += x["ok"]; tab[key][1] += 1
for k in sorted(tab):
    s, n = tab[k]
    print(f"   chosen kind {k[0]:6s} {k[1]:13s} {s:3d}/{n:3d} = {100 * s / n:.0f}%")

print("\n== (c) misses on usual tasks (control rate >= 0.6)")
for (a, r), P in sorted(passes.items()):
    for t, x in P.items():
        if x["rate"] >= 0.6 and not x["ok"]:
            print(f"   {a[:4]} r{r} {t:16s} rate {x['rate']:.2f} {x['kind']:28s} patch {x['patch']} | {(x['sel'] or x['err'])[:110]}")

print("\n== (d) crash precursors: per crashed attempt, the largest tool observations (chars) and big files read")
big_files = Counter(); obs_max = []
for lane in sorted(BASE.iterdir()):
    for arm_dir in sorted(p for p in lane.iterdir() if p.is_dir()):
        for rd in arm_dir.iterdir():
            P = passes[(arm_dir.name, int(rd.name.split("_")[1]))]
            for t, x in P.items():
                if not x["crash"]:
                    continue
                tr = json.load(open(rd / "traces" / f"trace_{t}.json", encoding="utf-8"))
                sizes = []
                for s in tr.get("steps", []):
                    o = (s.get("observation") or {}).get("content") or ""
                    calls = json.dumps(s.get("tool_calls") or s.get("message") or "")[:400]
                    fm = re.search(r'"(?:filepath|path|file_path)\\?"\s*:\s*\\?"([^"\\]+)', calls)
                    sizes.append((len(o), fm.group(1) if fm else "", (s.get("extra") or {}).get("author", "")))
                top = sorted(sizes, reverse=True)[:3]
                obs_max.append(top[0][0] if top else 0)
                for n, f, au in top:
                    if n > 8000 and f:
                        big_files[re.sub(r"/[a-z]{2}/", "/<lang>/", f)] += 1
                print(f"   {arm_dir.name[:4]} r{rd.name.split('_')[1]} {t:16s} top obs {[(n, f[-40:], au) for n, f, au in top]}")
print("   files behind >8k-char observations in crashed attempts:", big_files.most_common(10))
