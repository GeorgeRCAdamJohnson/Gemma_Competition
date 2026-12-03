"""Board model for E4B built from our attempt data, calibrated on our board draws.
1. Per-task single-attempt rates p_i for E4B on the public tasks our environment could grade (Outputs/_db_flip_rates.json,
   24,983 E4B attempts; tasks with gold OK in the plain notebook, n >= 10). This is the empirical difficulty SHAPE.
2. Best-of-3 per task: fit p3 = 1 - (1 - p)^k on the 39-task cohort, p = v1.1 control rate (task_rates.json, ~60 attempts
   per task), H3-family solves from the DB (H3 / H3P / H3P2 attempts); k = effective independent tries after selection.
3. The 58 board tasks come from private repos. Two ways the board can be harder than the public tasks:
   (A) a share f of board tasks is out of reach (p = 0), the rest drawn from the public shape;
   (B) every task is harder by a logit shift d.
   Fit f (or d) to the 13 single-attempt E4B board draws by simulation: sample 58-task boards, weight each by the
   likelihood of the observed draws (the same 58 tasks in every draw; only the attempts vary).
4. Predict board scores for one attempt and for best-of-3, and condition on H3's draw (4 tasks)."""
import csv, json, math, random, sqlite3, tarfile
from collections import defaultdict
random.seed(7)
score = lambda k: math.floor(k / 58 * 100) / 100
# board draws of single-attempt E4B packs (tasks = score*58 inverted through the truncation)
K = {0.01: 1, 0.03: 2, 0.05: 3, 0.06: 4, 0.08: 5}
REPAIR = [0.05, 0.06, 0.08, 0.05, 0.05, 0.03, 0.06]
OTHER = [0.06, 0.01, 0.01, 0.06, 0.05, 0.03]   # v1.1 LoRA, v1.1 no-LoRA, pack1 fresh x2, evidence-to-edit, E4B ca5
DRAWS = [K[s] for s in REPAIR + OTHER]
H3_DRAW = 4

rates = json.load(open(r"Outputs\_db_flip_rates.json"))["e4b"]
live = {r["iid"] for r in csv.DictReader(open(r"Outputs\_ext_evalkit\kaggle\gold_check_results.csv")) if r["plain"] == "True"}
shape = [(t, s, n) for t, (s, n) in rates.items() if t in live and n >= 10]
print(f"difficulty shape: {len(shape)} public tasks, {sum(n for _, _, n in shape)} attempts, "
      f"mean single-attempt rate {sum(s / n for _, s, n in shape) / len(shape):.3f}")
buckets = {"never (0)": 0, "rare (<0.15)": 0, "coin (0.15-0.6)": 0, "usual (0.6-0.9)": 0, "always (>=0.9)": 0}
for _, s, n in shape:
    p = s / n
    k = "never (0)" if s == 0 else "rare (<0.15)" if p < .15 else "coin (0.15-0.6)" if p < .6 else "usual (0.6-0.9)" if p < .9 else "always (>=0.9)"
    buckets[k] += 1
print("  ", buckets)

# ---- best-of-3 curve
tb = tarfile.open(r"colab_fasteval\_hyb3_ab_inputs.tar")
base = json.loads(tb.extractfile("task_rates.json").read())
c = sqlite3.connect("kb/attempts.sqlite")
h3 = defaultdict(lambda: [0, 0])
for t, fp, v in c.execute("""select task, fingerprint, max(coalesce(verified, resolved, 0)) from attempts
                             where arm in ('H3_parallel','H3P_parallel','H3P2_parallel') group by task, fingerprint"""):
    h3[t][0] += v or 0; h3[t][1] += 1
pairs = [(base[t], s, n) for t, (s, n) in h3.items() if t in base and n >= 4]
def ll(k):
    tot = 0.0
    for p, s, n in pairs:
        q = min(max(1 - (1 - p) ** k, 1e-4), 1 - 1e-4)
        tot += s * math.log(q) + (n - s) * math.log(1 - q)
    return tot
grid = [x / 20 for x in range(10, 81)]
kbest = max(grid, key=ll)
print(f"\nbest-of-3 curve: {len(pairs)} tasks, {sum(n for _, _, n in pairs)} H3-family attempts; "
      f"effective independent tries k = {kbest:.2f} (perfect pick would be 3.0)")
for p in (0.02, 0.06, 0.15, 0.35, 0.6, 0.9):
    print(f"   single {p:.2f} -> best-of-3 {1 - (1 - p) ** kbest:.2f}")
# per-tier multipliers (the A/B showed the gain is concentrated on rare tasks; one k cannot express that)
TIERS = [(0, 0.15, "rare"), (0.15, 0.6, "coin"), (0.6, 1.01, "usual+")]
MULT = {}
for lo, hi, name in TIERS:
    sel = [(p, s, n) for p, s, n in pairs if lo <= p < hi]
    exp = sum(p * n for p, s, n in sel); obs = sum(s for p, s, n in sel)
    MULT[name] = obs / exp if exp else 1.0
    print(f"   tier {name:7s} tasks {len(sel):2d} attempts {sum(n for _, _, n in sel):4d}: observed {obs} vs single-attempt "
          f"expected {exp:.1f} -> x{MULT[name]:.2f}")
def boost(p):
    m = MULT["rare"] if p < 0.15 else MULT["coin"] if p < 0.6 else MULT["usual+"]
    return min(0.99, p * m)

# ---- board simulation
def pb(ps):
    d = [1.0]
    for p in ps:
        d = [a * (1 - p) + b * p for a, b in zip(d + [0], [0] + d)]
    return d
def draw_task():
    t, s, n = random.choice(shape)
    a, b = s + 0.5, n - s + 0.5          # Beta posterior on the task's rate
    return random.betavariate(a, b)
def logit(p): return math.log(p / (1 - p))
def inv(x): return 1 / (1 + math.exp(-x))
def simulate(model, par, S=4000):
    out = []
    for _ in range(S):
        ps = []
        for _ in range(58):
            p = draw_task()
            if model == "A":
                p = 0.0 if random.random() < par else p
            else:
                p = inv(logit(min(max(p, 1e-4), 1 - 1e-4)) - par)
            ps.append(p)
        d1 = pb(ps)
        ps3 = [boost(p) for p in ps]
        d3 = pb(ps3)
        lik = 1.0
        for k in DRAWS:
            lik *= d1[k] if k < len(d1) else 0.0
        out.append((lik, d1, d3))
    return out

for model, pars, label in (("A", [x / 100 for x in range(60, 96, 3)], "share of board tasks out of reach f"),
                           ("B", [x / 10 for x in range(6, 61, 4)], "logit shift d")):
    print(f"\n== model {model}: {label}")
    best = []
    for par in pars:
        sims = simulate(model, par, S=1500)
        L = sum(l for l, _, _ in sims) / len(sims)
        best.append((L, par))
    Ls = sum(L for L, _ in best)
    for L, par in best:
        if L / Ls > 0.01:
            print(f"   {par:5.2f}  posterior {L / Ls:5.1%}")
    # posterior predictive: mix over parameters, weight boards by likelihood
    agg1, agg3, agg3h = [0.0] * 30, [0.0] * 30, [0.0] * 30
    wsum = wsumh = 0.0
    for L, par in best:
        if L / Ls < 0.01:
            continue
        for lik, d1, d3 in simulate(model, par, S=3000):
            w = lik
            wsum += w
            for k in range(min(30, len(d1))):
                agg1[k] += w * d1[k]
                agg3[k] += w * d3[k]
            wh = lik * (d3[H3_DRAW] if H3_DRAW < len(d3) else 0)   # also condition on H3's 0.06
            wsumh += wh
            for k in range(min(30, len(d3))):
                agg3h[k] += wh * d3[k]
    agg1 = [x / wsum for x in agg1]; agg3 = [x / wsum for x in agg3]; agg3h = [x / wsumh for x in agg3h]
    e1, e3, e3h = (sum(k * p for k, p in enumerate(a)) for a in (agg1, agg3, agg3h))
    print(f"   expected tasks: single {e1:.2f}, best-of-3 {e3:.2f} (gain {e3 - e1:+.2f}); after H3's 0.06: {e3h:.2f}")
    print(f"   {'score':>6s} {'single':>8s} {'best-of-3':>10s} {'b-o-3 | H3=0.06':>16s}")
    for k in range(1, 10):
        print(f"   {score(k):6.2f} {agg1[k]:8.1%} {agg3[k]:10.1%} {agg3h[k]:16.1%}")
    print(f"   P(best-of-3 >= 0.10) {sum(agg3h[6:]):.1%} | P(>= 0.12) {sum(agg3h[7:]):.1%} (next draw, given H3's 0.06)")
