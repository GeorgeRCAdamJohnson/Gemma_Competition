"""Offline test of tie-break rules for the best-of-3 selector, on every H3-family trace (H3P A/B, targeted A/B, scorer-like
129). A tie-break = >= 2 accepted candidates and no two identical. Per branch we rebuild the files it changed (accepted
edits through its skill script; a REJECTED check undoes the branch's edits, as the script does) and compare with the
gold patch's files (tasks.jsonl 'patch'). Rules: R0 = current pick (from the SELECTED line); R1 = file vote (the accepted
candidate whose file set is shared by the most other accepted candidates; ties -> R0's order); R2 = smallest file set."""
import json, re
from collections import Counter, defaultdict
from pathlib import Path
gold = {}
for line in open(r"Outputs\_kag_e4b-h3p-ab-kaggle-a\work\tasks.jsonl", encoding="utf-8"):
    t = json.loads(line)
    gold[t["instance_id"]] = set(re.findall(r"^\+\+\+ b/(\S+)", t["patch"], re.M))
for line in open(r"Outputs\ca5-31b-bc-facts\tasks.jsonl", encoding="utf-8"):
    t = json.loads(line)
    gold.setdefault(t["instance_id"], set(re.findall(r"^\+\+\+ b/(\S+)", t["patch"], re.M)))
ROOTS = [Path(r"Outputs\_kag_e4b-h3p-ab-kaggle-a\ab"), Path(r"Outputs\_kag_e4b-h3p2-target-a\ab"),
         Path(r"Outputs\_kag_e4b-scorerlike129-a\x\ab")]
cases = []
for root in ROOTS:
    for tr in root.rglob("H3*_parallel/round_*/traces/trace_*.json"):
        task = tr.stem.replace("trace_", "")
        res = {json.loads(l)["instance_id"]: json.loads(l) for l in (tr.parents[1] / "task_results.jsonl").read_text().splitlines() if l.strip()}
        if task not in res or task not in gold:
            continue
        steps = json.load(open(tr, encoding="utf-8")).get("steps", [])
        files = defaultdict(set)
        sel = None
        for s in steps:
            au = (s.get("extra") or {}).get("author", "")
            obs = (s.get("observation") or {}).get("content") or ""
            if "SELECTED:" in obs:
                sel = obs.replace('\\"', '"')
            m = re.match(r"fixer_c(\d)", au)
            if not m:
                continue
            b = int(m.group(1))
            for tc in s.get("tool_calls") or []:
                a = tc.get("arguments") or {}
                if tc.get("function_name") != "run_skill_script" or "edit.py" not in json.dumps(a) and "write.py" not in json.dumps(a):
                    continue
                path = (a.get("args") or {}).get("path") if isinstance(a.get("args"), dict) else None
                if not path:
                    continue
                if '\\"status\\": \\"ok\\"' in obs or '"status": "ok"' in obs:
                    if "REJECTED" in obs and "UNDONE" in obs:
                        files[b] = set()          # the script undid the branch's edits
                    else:
                        files[b].add(re.sub(r"^(\./|/workspace/)", "", path))
        if not sel:
            continue
        cand = {int(b): (v, k, int(sz)) for b, v, k, sz in re.findall(r"b(\d) (ACCEPTED|REJECTED|NONE) (\w+) (\d+)B", sel)}
        acc = [b for b, (v, k, sz) in cand.items() if v == "ACCEPTED" and sz > 0]
        m = re.search(r"\(accepted, (\d+) of (\d+) accepted", sel)
        if not m or int(m.group(1)) >= 2 or len(acc) < 2:
            continue
        pick = int(re.search(r"branch (\d)", sel).group(1))
        g = gold[task]
        def gold_hit(b): return bool(files[b] & g)
        def exact_files(b): return files[b] == g
        vote = {b: sum(1 for o in acc if o != b and files[o] and files[o] == files[b]) for b in acc}
        order = [pick] + [b for b in acc if b != pick]
        r1 = max(order, key=lambda b: (vote[b], b == pick))
        r1b = max(order, key=lambda b: (sum(1 for o in acc if o != b and files[o] & files[b]), b == pick))
        r2 = min(order, key=lambda b: (len(files[b]) or 99, b != pick))
        cases.append(dict(task=task, ok=str(res[task]["resolved"]) == "True", pick=pick, acc=acc,
                          gold_pick=gold_hit(pick), exact_pick=exact_files(pick),
                          gold_r1=gold_hit(r1), exact_r1=exact_files(r1), r1_diff=r1 != pick,
                          gold_r1b=gold_hit(r1b), exact_r1b=exact_files(r1b), r1b_diff=r1b != pick,
                          gold_r2=gold_hit(r2), exact_r2=exact_files(r2), r2_diff=r2 != pick,
                          any_gold=any(gold_hit(b) for b in acc), any_exact=any(exact_files(b) for b in acc),
                          all_same_files=len({frozenset(files[b]) for b in acc}) == 1))
n = len(cases)
print(f"tie-breaks with traces: {n} (solved {sum(c['ok'] for c in cases)})")
print(f"  all accepted candidates edited the same files: {sum(c['all_same_files'] for c in cases)} -> a file vote cannot help there")
print(f"  some accepted candidate touches a gold file: {sum(c['any_gold'] for c in cases)}; edits exactly the gold files: {sum(c['any_exact'] for c in cases)}")
for name, g, e, d in (("R0 current pick", "gold_pick", "exact_pick", None), ("R1 identical-file-set vote", "gold_r1", "exact_r1", "r1_diff"),
                      ("R1b overlapping-file vote", "gold_r1b", "exact_r1b", "r1b_diff"), ("R2 fewest files", "gold_r2", "exact_r2", "r2_diff")):
    changed = sum(c[d] for c in cases) if d else 0
    print(f"  {name:28s} pick touches gold {sum(c[g] for c in cases):3d}/{n} | exactly gold files {sum(c[e] for c in cases):3d}/{n}"
          + (f" | changes the pick in {changed}" if d else ""))
s_gold = [c["ok"] for c in cases if c["gold_pick"]]; s_nog = [c["ok"] for c in cases if not c["gold_pick"]]
print(f"  solve rate when the pick touches gold {sum(s_gold)}/{len(s_gold)}, when not {sum(s_nog)}/{len(s_nog)}")
moved = [c for c in cases if c["r1b_diff"]]
print(f"  R1b changes {len(moved)} picks: gold-touch {sum(c['gold_pick'] for c in moved)} -> {sum(c['gold_r1b'] for c in moved)}; "
      f"current pick solved {sum(c['ok'] for c in moved)} of them")
