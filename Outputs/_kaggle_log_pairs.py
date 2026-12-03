"""Paired table from a pasted Kaggle A/B log (TASK_END lines). usage: _kaggle_log_pairs.py <log file> [armA armB]"""
import re, sys
from collections import defaultdict
path = sys.argv[1]
A, B = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("C_v11", "H3_parallel")
pat = re.compile(r"TASK_END r(\d+) (\S+) (\S+)\s+(SOLVED|failed)\s+(\d+)s calls (\S+) patch (\S+)(?: ERR (.*?))? \|")
res = {}
for m in pat.finditer(open(path, encoding="utf-8", errors="replace").read()):
    rnd, arm, task, st, dur, calls, patch, err = m.groups()
    res[(int(rnd), arm, task)] = dict(ok=st == "SOLVED", dur=int(dur), patch=patch, err=(err or "").strip())
rounds = sorted({k[0] for k in res})
tot = defaultdict(lambda: [0, 0, 0, 0, 0])  # pairs, A, B, onlyA, onlyB
crash = defaultdict(list)
for (r, arm, t), v in res.items():
    if "TaskGroup" in v["err"]:
        crash[arm].append((r, t, v["patch"]))
for r in rounds:
    for (rr, arm, t), v in res.items():
        if rr != r or arm != B or (r, A, t) not in res:
            continue
        a, b = res[(r, A, t)]["ok"], v["ok"]
        s = tot[r]; s[0] += 1; s[1] += a; s[2] += b; s[3] += a and not b; s[4] += b and not a
print(f"{'round':>5} {'pairs':>5} {A:>12} {B:>12} {'only'+A[:1]:>6} {'only'+B[:2]:>6}  done A/B")
P = [0] * 5
for r in rounds:
    s = tot[r]; P = [x + y for x, y in zip(P, s)]
    na = sum(1 for k in res if k[0] == r and k[1] == A); nb = sum(1 for k in res if k[0] == r and k[1] == B)
    print(f"{r:>5} {s[0]:>5} {s[1]:>12} {s[2]:>12} {s[3]:>6} {s[4]:>6}  {na}/{nb}")
z = (P[4] - P[3]) / (P[3] + P[4]) ** 0.5 if P[3] + P[4] else 0
print(f"{'all':>5} {P[0]:>5} {P[1]:>12} {P[2]:>12} {P[3]:>6} {P[4]:>6}   per39 {39 * (P[2] - P[1]) / max(P[0], 1):+.2f}  z {z:+.2f}")
for arm in (A, B):
    n = sum(1 for k in res if k[1] == arm)
    print(f"crashes {arm}: {len(crash[arm])}/{n}", sorted(crash[arm]))
    caps = sum(1 for k, v in res.items() if k[1] == arm and v["dur"] >= 890)
    print(f"  at 15-min cap: {caps}/{n}; mean dur {sum(v['dur'] for k, v in res.items() if k[1] == arm) / max(n, 1):.0f}s")
wins = defaultdict(lambda: [0, 0, 0, 0])
for (r, arm, t), v in res.items():
    if arm == B and (r, A, t) in res:
        a = res[(r, A, t)]["ok"]
        w = wins[t]; w[0] += a; w[1] += v["ok"]; w[2] += 1
print("per task (pairs): task  A-solves  B-solves  n")
for t, w in sorted(wins.items(), key=lambda kv: kv[1][1] - kv[1][0]):
    if w[0] != w[1]:
        print(f"  {t:16s} {w[0]:>3} {w[1]:>3} {w[2]:>3}")
