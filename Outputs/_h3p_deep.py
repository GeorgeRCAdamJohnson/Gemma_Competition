"""Deep read of the H3 vs H3P Kaggle A/B traces (Outputs/_kag_e4b-h3p-ab-kaggle-a): per task and pass, how the solve
(or failure) came about: selector outcome (agreement, per-branch verdicts), in-branch checks, quorum stops, crashes and
whether a crashed attempt still scored through the provisional root. Then: why H3P r1 reached 17."""
import json, os, re, tarfile
from collections import Counter, defaultdict
from pathlib import Path
BASE = Path(os.environ.get("AB_DIR", r"Outputs\_kag_e4b-h3p-ab-kaggle-a\ab"))  # e.g. Outputs\_kag_e4b-h3p2-target-a\ab
tb = tarfile.open(r"colab_fasteval\_hyb3_ab_inputs.tar")
RATES = json.loads(tb.extractfile("task_rates.json").read())


def read_pass(d):
    rows = {}
    for l in (d / "task_results.jsonl").read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            rows[r["instance_id"]] = r
    out = {}
    for t, r in rows.items():
        rec = dict(ok=str(r["resolved"]) == "True", err=str(r.get("error") or ""), patch=int(float(r.get("agent_patch_size") or 0)),
                   dur=float(r.get("duration_seconds") or 0), rate=RATES.get(t, 0.0))
        rec["crash"] = "TaskGroup" in rec["err"]
        tp = d / "traces" / f"trace_{t}.json"
        sel, checks, stops, quorum_skip = None, Counter(), 0, 0
        if tp.exists():
            tr = json.load(open(tp, encoding="utf-8"))
            for s in tr.get("steps", []):
                obs = (s.get("observation") or {}).get("content") or ""
                if "SELECTED:" in obs:
                    m = re.search(r"SELECTED: ([^\\]*?)(?:\.|\\n)? Call submit_patch", obs.replace('\\"', '"'))
                    sel = (m.group(1) if m else obs[obs.find("SELECTED:"):][:300])
                for m in re.finditer(r'\\"check\\": \\"(ACCEPTED|REJECTED|NOTE)', obs):
                    checks[m.group(1)] += 1
                if "STOP: fixers" in obs:
                    stops += 1
                if "SKIPPED: branches" in obs:
                    quorum_skip += 1
        rec.update(sel=sel, checks=dict(checks), stops=stops, qskip=quorum_skip)
        if rec["crash"]:
            rec["kind"] = "crash, provisional patch" if rec["patch"] else "crash, EMPTY"
        elif not sel:
            rec["kind"] = "no selector line"
        else:
            m = re.search(r"\((accepted, (\d+) of (\d+) accepted candidates agree|no accepted candidate[^)]*)\)", sel)
            if not m:
                rec["kind"] = "selector: " + sel[:40]
            elif m.group(2):
                agree, nacc = int(m.group(2)), int(m.group(3))
                rec["kind"] = ("unanimous" if agree == nacc and nacc >= 2 else
                               "majority" if agree >= 2 else
                               "only 1 accepted" if nacc == 1 else "1 of %d (tie-break)" % nacc)
                rec["agree"], rec["nacc"] = agree, nacc
            else:
                rec["kind"] = "no accepted -> lowest score"
        out[t] = rec
    return out


passes = {}
for lane in sorted(BASE.iterdir()):
    for arm_dir in sorted(p for p in lane.iterdir() if p.is_dir()):
        for rd in arm_dir.iterdir():
            passes[(arm_dir.name, int(rd.name.split("_")[1]))] = read_pass(rd)

print("== solves by mechanism (per arm, 4 rounds)")
for arm in ("H3_parallel", "H3P_parallel"):
    tot, solved = Counter(), Counter()
    for (a, r), P in passes.items():
        if a != arm:
            continue
        for t, x in P.items():
            tot[x["kind"]] += 1
            solved[x["kind"]] += x["ok"]
    print(" ", arm)
    for k in sorted(tot, key=lambda k: -tot[k]):
        print(f"    {k:30s} {solved[k]:3d} solved / {tot[k]:3d}  ({100 * solved[k] / tot[k]:.0f}%)")

print("\n== luck check: solved tasks' historical control rate (surprise = sum of 1-rate over solves; expected = sum of rates)")
for (a, r), P in sorted(passes.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    s = [t for t, x in P.items() if x["ok"]]
    print(f"  r{r} {a:13s} solved {len(s):2d} | expected {sum(x['rate'] for x in P.values()):.1f} | "
          f"low-rate (<0.3) solves {sum(P[t]['rate'] < 0.3 for t in s)} | high-rate (>=0.7) misses "
          f"{sum(1 for t, x in P.items() if not x['ok'] and x['rate'] >= 0.7)}")

print("\n== H3P r1 (17) vs H3 r1 (12), same lane gpu0, same tasks")
A, B = passes[("H3_parallel", 1)], passes[("H3P_parallel", 1)]
for t in sorted(B, key=lambda t: -B[t]["rate"]):
    a, b = A.get(t), B[t]
    if b["ok"] or (a and a["ok"]):
        mark = "  both" if (a and a["ok"]) and b["ok"] else ("H3P+" if b["ok"] else "H3+ ")
        print(f"  {mark} {t:16s} rate {b['rate']:.2f} | H3P {b['kind']:26s} checks {b['checks']} | "
              f"H3 {'OK' if a and a['ok'] else '--'} {a['kind'] if a else '?':26s} checks {a['checks'] if a else ''}")
print("\n== H3P r1 solves: selector detail")
for t in sorted(B, key=lambda t: -B[t]["rate"]):
    if B[t]["ok"]:
        print(f"  {t:16s} {B[t]['rate']:.2f} {(B[t]['sel'] or B[t]['kind'])[:170]}")
print("\n== the 5 H3P-only wins in r1: what H3 did on the same task")
for t in B:
    if B[t]["ok"] and not A[t]["ok"]:
        print(f"  {t}: H3 -> {A[t]['kind']}; patch {A[t]['patch']}; sel {(A[t]['sel'] or '')[:200]}")
print("\n== failures with an accepted branch the selector did not pick (H3P, all rounds)")
miss = 0
for (a, r), P in passes.items():
    if a == "H3P_parallel":
        for t, x in P.items():
            if not x["ok"] and x.get("nacc", 0) >= 2 and x.get("agree", 0) < x.get("nacc", 0):
                miss += 1
                print(f"  r{r} {t:16s} {x['sel'][:160]}")
print("  count", miss)
