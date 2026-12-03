"""Ceiling of best-of-k with a perfect selector, from measured per-task E4B and 31B solve rates on live tasks."""
import json
r = json.load(open("Outputs/_db_flip_rates.json"))
live = {l.split(",")[0] for l in open("Outputs/_ext_evalkit/kaggle/gold_check_results.csv").read().splitlines()[1:]
        if l.split(",")[2] == "True"}
for fam in ("e4b", "31b"):
    ps = [s / n for t, (s, n) in r[fam].items() if t in live and n >= 10]
    print(fam, len(ps), "tasks:", ", ".join(f"pass@{k} {sum(1 - (1 - p) ** k for p in ps):.1f}" for k in (1, 2, 3, 5, 10)))
