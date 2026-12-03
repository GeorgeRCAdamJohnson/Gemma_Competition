"""Best-of-3 PARALLEL fresh fixers: offline simulation on the v1.1 kernels (independent real attempts, 100 per task on
39 tasks). Parallel fresh attempts are independent samples, unlike sequential retries (which degrade, L25810), so
resampling real attempts is a fair model. Selectors use only information available at run time:
gate verdict (last gate ACCEPTED), gate accept kind (tests ran vs blind), patch agreement, patch size."""
import json, random, re, sqlite3, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, ".")
from kaggle_pkg.tool_lora_runner import verified_solve

KERNELS = ["e4b-v11-lora-ab-r10-a", "e4b-v11-lora-ab-r10-b", "e4b-v11-ep2-ab-r10-a", "e4b-v11-ep2-ab-r10-b",
           "e4b-v11-ep3-ab-r10-c"]


def norm(p):
    return tuple(sorted(l.strip() for l in p.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---")) and l[1:].strip()))


by = defaultdict(list)
for k in KERNELS:
    base = Path(f"Outputs/{k}/results")
    d = json.loads((base / "lora_progress.json").read_text())
    rs = d["tasks"] if isinstance(d, dict) else d
    for r in (x for g in rs for x in (g if isinstance(g, list) else [g])):
        t, arm, rnd = r["id"], r["arm"], int(r["round"])
        out = base / "lora_results" / arm / f"round_{rnd}" / t
        tr = out / "traces" / f"trace_{t}.json"
        pp = out / "patches" / f"{t}.patch"
        gate, kind = "none", "none"
        if tr.is_file():
            for s in json.loads(tr.read_text(encoding="utf-8"))["steps"]:
                for c in s.get("tool_calls") or []:
                    if c["function_name"] == "run_skill_script":
                        o = json.dumps(s.get("observation") or "")
                        gate = "ACCEPTED" if "ACCEPTED" in o else "REJECTED"
                        kind = ("blind" if "no existing test" in o.lower() else "tests") if gate == "ACCEPTED" else "-"
        patch = pp.read_text(encoding="utf-8", errors="replace") if pp.is_file() else ""
        by[t].append(dict(solved=bool(verified_solve(r, arm="base" if arm == "control" else "adapter")),
                          gate=gate, kind=kind, key=norm(patch), size=len(patch), has=bool(patch.strip()),
                          secs=(r.get("wall_end") or 0) - (r.get("wall_start") or 0)))
print("tasks", len(by), "attempts", sum(map(len, by.values())))
acc = [a for v in by.values() for a in v if a["gate"] == "ACCEPTED"]
print(f"P(solved | accepted, tests) {st.mean(a['solved'] for a in acc if a['kind']=='tests'):.3f}, "
      f"(accepted, blind) {st.mean(a['solved'] for a in acc if a['kind']=='blind'):.3f}, "
      f"(rejected) {st.mean(a['solved'] for v in by.values() for a in v if a['gate']=='REJECTED'):.3f}, "
      f"(no gate) {st.mean(a['solved'] for v in by.values() for a in v if a['gate']=='none'):.3f}")


def pick(c, rule, rng):
    if rule == "random":
        return rng.choice(c)
    if rule == "oracle":
        return max(c, key=lambda a: a["solved"])
    acc = [a for a in c if a["gate"] == "ACCEPTED"]
    if rule == "accepted":
        return rng.choice(acc) if acc else rng.choice(c)
    if rule == "accepted, tests-ran first":
        t = [a for a in acc if a["kind"] == "tests"]
        return rng.choice(t or acc or c)
    if rule == "accepted + agreement":
        pool = acc or [a for a in c if a["has"]] or c
        cnt = Counter(a["key"] for a in pool if a["has"])
        best = max(pool, key=lambda a: (cnt.get(a["key"], 0), a["kind"] == "tests", rng.random()))
        return best
    if rule == "accepted, smallest patch":
        pool = [a for a in (acc or c) if a["has"]] or c
        return min(pool, key=lambda a: (a["size"], rng.random()))
    raise ValueError(rule)


rng = random.Random(0)
RULES = ["random", "accepted", "accepted, tests-ran first", "accepted + agreement", "accepted, smallest patch", "oracle"]
for k in (2, 3, 5):
    res = {r: [] for r in RULES}
    for _ in range(300):
        for r in RULES:
            res[r].append(sum(pick(rng.sample(v, k), r, rng)["solved"] for v in by.values()))
    print(f"k={k}: " + " | ".join(f"{r} {st.mean(v):.2f}" for r, v in res.items()))
single = st.mean(sum(rng.choice(v)["solved"] for v in by.values()) for _ in range(300))
print(f"single attempt baseline {single:.2f} per 39-task round")
