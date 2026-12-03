"""Which mixes of task difficulty on the 58-task public board are consistent with our E4B board draws, and what they
predict for best-of-3 (H3/H3P). Board score = floor(k/58*100)/100. Draws of the single-attempt pack (repair-decisions v1):
0.05, 0.06, 0.08, 0.05, 0.05, 0.03, 0.06 -> k = 3, 4, 5, 3, 3, 2, 4. Tier solve rates for one E4B attempt come from our
data (always ~0.95, usual ~0.7, coin-flip ~0.35, rare ~0.06); best-of-3 multipliers per tier from the H3P A/B
(Outputs/_h3p_deep.py rate buckets: rare x2.5, coin-flip x1.3, usual x0.92, always x0.98)."""
import itertools, math
draws = [3, 4, 5, 3, 3, 2, 4]
m = sum(draws) / len(draws)
v = sum((d - m) ** 2 for d in draws) / (len(draws) - 1)
print(f"single-attempt pack on the board: mean {m:.2f} tasks, sample var {v:.2f} (n={len(draws)})")
P1 = {"always": 0.95, "usual": 0.70, "coin": 0.35, "rare": 0.06}
MULT = {"always": 0.98, "usual": 0.92, "coin": 1.30, "rare": 2.5}
score = lambda k: math.floor(k / 58 * 100) / 100


def dist(ps):
    d = [1.0]
    for p in ps:
        d = [a * (1 - p) + (b * p) for a, b in zip(d + [0], [0] + d)]
    return d


fits = []
for na, nu, nc, nr in itertools.product(range(0, 6), range(0, 6), range(0, 10), range(0, 30)):
    if na + nu + nc + nr > 58:
        continue
    ps = [P1["always"]] * na + [P1["usual"]] * nu + [P1["coin"]] * nc + [P1["rare"]] * nr
    mu = sum(ps); var = sum(p * (1 - p) for p in ps)
    if abs(mu - m) <= 0.25 and 0.5 <= var <= 1.6:   # mean fits; variance loosely (7 draws)
        d = dist(ps)
        lik = 1.0
        for k in draws:
            lik *= d[k] if k < len(d) else 0
        fits.append((lik, (na, nu, nc, nr), mu, var))
fits.sort(reverse=True)
tot = sum(f[0] for f in fits)
print(f"\n{len(fits)} mixes fit; the 8 most likely (always / usual / coin-flip / rare; the rest never solved):")
print(f"{'mix':>16s} {'likelihood':>10s} {'single mean':>11s} {'best-of-3 mean':>14s}  P(score) for best-of-3")
agg = [0.0] * 20; agg1 = [0.0] * 20
for lik, mix, mu, var in fits:
    tiers = ["always"] * mix[0] + ["usual"] * mix[1] + ["coin"] * mix[2] + ["rare"] * mix[3]
    ps3 = [min(0.99, P1[t] * MULT[t]) for t in tiers]
    ps1 = [P1[t] for t in tiers]
    d3, d1 = dist(ps3), dist(ps1)
    w = lik / tot
    for k, p in enumerate(d3[:20]):
        agg[k] += w * p
    for k, p in enumerate(d1[:20]):
        agg1[k] += w * p
for lik, mix, mu, var in fits[:8]:
    tiers = ["always"] * mix[0] + ["usual"] * mix[1] + ["coin"] * mix[2] + ["rare"] * mix[3]
    ps3 = [min(0.99, P1[t] * MULT[t]) for t in tiers]
    d3 = dist(ps3)
    top = sorted(((p, k) for k, p in enumerate(d3)), reverse=True)[:3]
    print(f"{str(mix):>16s} {lik / tot:10.3f} {mu:11.2f} {sum(ps3):14.2f}  " +
          ", ".join(f"{score(k):.2f}: {p:.0%}" for p, k in sorted(top, key=lambda x: x[1])))
print("\nweighted over all fitting mixes -- probability of each board score:")
print(f"{'tasks':>5s} {'score':>6s} {'single attempt':>15s} {'best-of-3':>10s}")
for k in range(0, 10):
    print(f"{k:5d} {score(k):6.2f} {agg1[k]:15.1%} {agg[k]:10.1%}")
e1 = sum(k * p for k, p in enumerate(agg1)); e3 = sum(k * p for k, p in enumerate(agg))
print(f"expected tasks: single {e1:.2f} ({score(round(e1)):.2f}), best-of-3 {e3:.2f}; "
      f"P(best-of-3 >= 7 tasks = 0.12) {sum(agg[7:]):.1%}; P(<= 3 tasks) {sum(agg[:4]):.1%}")
