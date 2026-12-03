import sqlite3, json, tarfile
ids = set(json.loads(tarfile.open(r"colab_fasteval\_hyb3_ab_inputs.tar").extractfile("ab_tasks.json").read()))
c = sqlite3.connect("kb/attempts.sqlite")
print("DB built:", c.execute("select value from meta where key like '%built%' or key like '%time%' limit 1").fetchone())
rows = c.execute("""select exp, arm, round, coalesce(node,0), task, coalesce(verified, resolved) from attempts
                    where lower(model) like '%e4b%' or lower(coalesce(model_basis,'')) like '%e4b%' or lower(exp) like '%e4b%'""").fetchall()
from collections import defaultdict
g = defaultdict(dict)
for exp, arm, rnd, node, task, ok in rows:
    if task in ids:
        g[(exp, arm, rnd, node)][task] = max(g[(exp, arm, rnd, node)].get(task, 0), ok or 0)
full = [(sum(v.values()), k, len(v)) for k, v in g.items() if len(v) >= 39]
full.sort(reverse=True)
print("passes covering all 39 tasks:", len(full))
for s, k, n in full[:12]:
    print(s, k)
import statistics
print("mean", round(statistics.mean(s for s, _, _ in full), 2), "sd", round(statistics.pstdev(s for s, _, _ in full), 2))
