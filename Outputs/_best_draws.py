"""Our best E4B and 31B board draws vs the rest of their packs (Outputs/_submissions.json, Outputs/_leaderboard/).

1. Private denominator: check every private score on the board against floor(100*k/58)/100.
2. Every scored draw converted to tasks (k of 58 on each board), grouped by pack family.
3. Is the best draw a better pack or a lucky draw? Compare with the family and with all draws of that model.
4. Do public and private move together within a draw (shared run-level luck)?
"""
import csv
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

O = Path(__file__).resolve().parent
subs = json.load(open(O / "_submissions.json", encoding="utf-8"))

# 1 ---- private denominator
K58 = {math.floor(100 * k / 58) / 100: k for k in range(59)}
lb = list(csv.DictReader(open(O / "_leaderboard" / "lb_private.csv", encoding="utf-8")))
vals = sorted({float(r["score"]) for r in lb})
miss = [v for v in vals if v not in K58]
print("private distinct values:", vals)
print("all match k/58 truncated:", not miss, "| not matching:", miss)


def tasks(v):
    return K58[float(v)] if v not in (None, "") else None


# 2 ---- families
def family(s):
    u, d = (s["url"] or "").lower(), (s["desc"] or "").lower()
    if "h3p-hybrid" in u or "h3-hybrid" in u:
        return "E4B best-of-3"
    if "v11-t15-lora" in u:
        return "E4B v1.1 LoRA"
    if "v11-t15-nolora" in u:
        return "E4B v1.1 no-LoRA"
    if "repair-decisions-v1" in u and "rule" not in u:
        return "E4B repair decisions v1"
    if "retry-fresh" in u:
        return "E4B fresh retry"
    if d.startswith("e4b"):
        return "E4B other"
    if "a3-hard" in u:
        return "31B A3 hard"
    if "bc-time10" in u:
        return "31B ca5 + caps"
    if "mobile-ca5" in u or d.startswith("ca5"):
        return "31B ca5"
    return "31B other"


rows = []
for s in subs:
    pu, pr = tasks(s["score"]), tasks(s.get("private"))
    if pu is None or pr is None:
        continue
    rows.append(dict(ref=s["ref"], date=s["date"][:10], fam=family(s), pub=pu, prv=pr, e4b=family(s).startswith("E4B")))

fam = defaultdict(list)
for r in rows:
    fam[r["fam"]].append(r)
print(f"\n{'family':26s} {'n':>2s} {'public k/58':>16s} {'private k/58':>16s} {'both /116':>10s}  draws (pub/prv)")
for f, rs in sorted(fam.items(), key=lambda kv: -st.mean(r["prv"] for r in kv[1])):
    pu = [r["pub"] for r in rs]; pr = [r["prv"] for r in rs]
    sd = lambda x: st.stdev(x) if len(x) > 1 else 0.0
    print(f"{f:26s} {len(rs):2d} {st.mean(pu):6.2f} (sd {sd(pu):4.2f}) {st.mean(pr):6.2f} (sd {sd(pr):4.2f}) "
          f"{st.mean(p + q for p, q in zip(pu, pr)):10.2f}  " + " ".join(f"{r['pub']}/{r['prv']}" for r in rs))


# 3 ---- best draws vs the rest of the model's draws
def binom_tail(n, p, k):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


for model, best_ref in (("31B", 57424022), ("E4B", None)):
    rs = [r for r in rows if r["e4b"] == (model == "E4B")]
    if best_ref is None:
        best = max(rs, key=lambda r: (r["prv"], r["pub"]))
    else:
        best = next(r for r in rs if r["ref"] == best_ref)
    others = [r for r in rs if r is not best]
    mp = st.mean(r["prv"] for r in others); sp = st.stdev(r["prv"] for r in others)
    mb = st.mean(r["pub"] for r in others)
    print(f"\n{model}: best private draw {best['ref']} ({best['fam']}, {best['date']}) = {best['pub']}/58 public, "
          f"{best['prv']}/58 private")
    print(f"  other {len(others)} {model} draws: private mean {mp:.2f} sd {sp:.2f} (binomial sd at that rate "
          f"{math.sqrt(58 * mp / 58 * (1 - mp / 58)):.2f}); public mean {mb:.2f}")
    print(f"  private z vs others {(best['prv'] - mp) / sp:+.2f}; P(>= {best['prv']} | binomial 58, p={mp / 58:.3f}) = "
          f"{binom_tail(58, mp / 58, best['prv']):.3f}")
    n = len(rs)
    print(f"  chance the best of {n} draws reaches {best['prv']} by luck alone: "
          f"{1 - (1 - binom_tail(58, mp / 58, best['prv'])) ** n:.2f}")
    # both boards: 116 independent tasks given the agent
    mt = st.mean(r["pub"] + r["prv"] for r in others)
    kt = best["pub"] + best["prv"]
    print(f"  both boards: best {kt}/116 vs others' mean {mt:.2f}; P(>= {kt} | binomial 116, p={mt / 116:.3f}) = "
          f"{binom_tail(116, mt / 116, kt):.4f}; best-of-{n} by luck: {1 - (1 - binom_tail(116, mt / 116, kt)) ** n:.2f}")

# LoRA vs no-LoRA (only two single draws, same pack otherwise)
a = fam["E4B v1.1 LoRA"][0]; b = fam["E4B v1.1 no-LoRA"][0]
ka, kb = a["pub"] + a["prv"], b["pub"] + b["prv"]
p_exact = sum(math.comb(ka + kb, i) for i in range(ka, ka + kb + 1)) / 2 ** (ka + kb)
print(f"\nE4B v1.1 LoRA {ka}/116 vs no-LoRA {kb}/116 (conditional binomial, one-sided p = {p_exact:.3f}; two-sided "
      f"{min(1, 2 * p_exact):.3f})")

# 4 ---- public/private correlation within a draw
for model in ("31B", "E4B"):
    rs = [r for r in rows if r["e4b"] == (model == "E4B")]
    # remove family means so a better pack does not create the correlation
    fm = {f: (st.mean(r["pub"] for r in g), st.mean(r["prv"] for r in g)) for f, g in fam.items()}
    x = [r["pub"] - fm[r["fam"]][0] for r in rs]; y = [r["prv"] - fm[r["fam"]][1] for r in rs]
    c = sum(a * b for a, b in zip(x, y)) / math.sqrt(sum(a * a for a in x) * sum(b * b for b in y))
    print(f"{model}: within-family public/private correlation r = {c:+.2f} over {len(rs)} draws")
