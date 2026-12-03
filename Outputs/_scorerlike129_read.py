"""Read comfyops/e4b-scorerlike129-a: C_v11 vs H3P on all 129 public tasks in the scorer-like sandbox. Paired table, by
repo, by AmbrosM's classes, by whether our old environment could grade the task, crashes and time."""
import csv, json, math, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, "Outputs")
B = Path(r"Outputs\_kag_e4b-scorerlike129-a\x")
rows = {}
for f in B.glob("ab/gpu*/*/round_*/task_results.jsonl"):
    arm = f.parts[-3]
    for l in f.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            rows[(arm, r["instance_id"])] = dict(ok=str(r["resolved"]) == "True", err=str(r.get("error") or ""),
                                                 patch=int(float(r.get("agent_patch_size") or 0)), dur=float(r.get("duration_seconds") or 0))
ns = {}
exec(open(r"Outputs\_ambrosm_check.py", encoding="utf-8").read().split("c = sqlite3.connect")[0], ns)
CLS = ns["CLS"]
ours = {r["iid"]: r for r in csv.DictReader(open(r"Outputs\_ext_evalkit\kaggle\gold_check_results.csv"))}
zb = {r["instance_id"]: r for r in csv.DictReader(open(r"Outputs\_ext_zbig\gold_patch_check.csv"))}
tasks = sorted({t for _, t in rows})
A, Bm = "C_v11", "H3P_parallel"
both = [t for t in tasks if (A, t) in rows and (Bm, t) in rows]
c = sum(rows[(A, t)]["ok"] for t in both); h = sum(rows[(Bm, t)]["ok"] for t in both)
oc = [t for t in both if rows[(A, t)]["ok"] and not rows[(Bm, t)]["ok"]]
oh = [t for t in both if rows[(Bm, t)]["ok"] and not rows[(A, t)]["ok"]]
z = (len(oh) - len(oc)) / math.sqrt(len(oh) + len(oc))
print(f"paired {len(both)} tasks: C_v11 {c} ({100 * c / len(both):.1f}%) vs H3P {h} ({100 * h / len(both):.1f}%); "
      f"only C {len(oc)} {oc}; only H3P {len(oh)}; z {z:+.2f}")
print("   only H3P:", oh)
def tab(keyf, title):
    print(f"\n== by {title}")
    g = defaultdict(list)
    for t in both:
        g[keyf(t)].append(t)
    print(f"   {'group':28s} {'tasks':>5s} {'C':>4s} {'H3P':>4s}")
    for k in sorted(g):
        ts = g[k]
        print(f"   {k:28s} {len(ts):5d} {sum(rows[(A, t)]['ok'] for t in ts):4d} {sum(rows[(Bm, t)]['ok'] for t in ts):4d}")
tab(lambda t: t.split("_")[0], "repository")
tab(lambda t: CLS.get(t, "?"), "AmbrosM class (31B)")
tab(lambda t: ("old env: gradable" if ours[t]["plain"] == "True" else "old env: only with fixes" if ours[t]["envfix"] == "True"
               else "old env: NOT gradable") + (" | gold fails here" if zb[t]["gold_passes_scorer_like"] != "True" else ""),
    "gradability in our old environment")
print("\n== crashes and time")
for arm in (A, Bm):
    rs = [rows[(arm, t)] for t in both]
    tg = [r for r in rs if "TaskGroup" in r["err"]]; ov = [r for r in rs if "ContextWindow" in r["err"]]
    cap = [r for r in rs if r["dur"] >= 890]
    print(f"   {arm:13s} TaskGroup crashes {len(tg)} (empty {sum(r['patch'] == 0 for r in tg)}), context overflow {len(ov)}, "
          f"15-min cap {len(cap)}, mean {sum(r['dur'] for r in rs) / len(rs):.0f} s")
print("\n== tasks solved, with old-env status")
for t in both:
    a, b = rows[(A, t)]["ok"], rows[(Bm, t)]["ok"]
    if a or b:
        print(f"   {t:16s} C {'Y' if a else '-'}  H3P {'Y' if b else '-'}  class {CLS.get(t, '?'):8s} old env plain {ours[t]['plain']:5s} fix {ours[t]['envfix']}")
