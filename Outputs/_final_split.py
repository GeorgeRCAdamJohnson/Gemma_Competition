import re
txt = open(r"C:\Users\biges\Gemma\Gemma_Competition\train\LOgs", encoding="utf-8", errors="replace").read()
pat = re.compile(r"TASK_END r(\d+) (\S+) (\S+)\s+(SOLVED|failed)\s+(\d+)s calls (\S+) patch (\S+)(?: ERR (.*?))? \|")
res = {}
for m in pat.finditer(txt):
    r, arm, t, st, d, calls, patch, err = m.groups()
    res[(int(r), arm, t)] = dict(ok=st == "SOLVED", dur=int(d), calls=calls, patch=patch, err=err or "")
def stats(arm, rounds):
    rows = [v for (r, a, t), v in res.items() if a == arm and r in rounds]
    cr = [v for v in rows if "TaskGroup" in v["err"]]
    return dict(n=len(rows), solved=sum(v["ok"] for v in rows), crashes=len(cr), empty=sum(v["patch"] == "0" for v in cr),
                cap=sum(v["dur"] >= 890 for v in rows), mean=round(sum(v["dur"] for v in rows) / max(len(rows), 1)),
                zero=sum(v["calls"] == "0" for v in rows))
def pairs(A, B, rounds):
    P = [0] * 5
    for r in rounds:
        for (rr, a, t), v in res.items():
            if rr == r and a == B and (r, A, t) in res:
                x, y = res[(r, A, t)]["ok"], v["ok"]
                P[0] += 1; P[1] += x; P[2] += y; P[3] += x and not y; P[4] += y and not x
    z = (P[4] - P[3]) / (P[3] + P[4]) ** 0.5 if P[3] + P[4] else 0
    return P, round(39 * (P[2] - P[1]) / max(P[0], 1), 2), round(z, 2)
print("H3P run (rounds 1-4):")
for a in ("H3_parallel", "H3P_parallel"):
    print("  ", a, stats(a, {1, 2, 3, 4}))
print("   pairs [n, H3, H3P, onlyH3, onlyH3P]", pairs("H3_parallel", "H3P_parallel", [1, 2, 3, 4]))
print("H3 vs C run, valid lanes (rounds 5,6,7,8,11,12):")
V = {5, 6, 7, 8, 11, 12}
for a in ("C_v11", "H3_parallel"):
    print("  ", a, stats(a, V))
print("   pairs [n, C, H3, onlyC, onlyH3]", pairs("C_v11", "H3_parallel", sorted(V)))
for r in sorted(V):
    print("   round", r, pairs("C_v11", "H3_parallel", [r])[0][1:3])
print("gpu2 lane (r9, r10):", stats("H3_parallel", {9, 10}), "C r9", stats("C_v11", {9}))
