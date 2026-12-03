"""Per-branch fixer behaviour in the H3/H3P A/B traces: reads, repeated reads of the same file, read chars, peak prompt
tokens, run_skill_script argument errors (missing skill_name etc.), edit-script errors. Split by attempt outcome
(crashed / solved / failed). Outputs/_kag_e4b-h3p-ab-kaggle-a."""
import json, re
from collections import Counter, defaultdict
from pathlib import Path
src = open("Outputs/_h3p_deep.py", encoding="utf-8").read().split('print("== solves by mechanism')[0]
ns = {}; exec(src, ns); passes = ns["passes"]; BASE = ns["BASE"]
agg = defaultdict(lambda: defaultdict(list))
errs = Counter(); err_examples = {}
for lane in sorted(BASE.iterdir()):
    for arm_dir in sorted(p for p in lane.iterdir() if p.is_dir()):
        for rd in arm_dir.iterdir():
            rnd = int(rd.name.split("_")[1]); P = passes[(arm_dir.name, rnd)]
            for t, x in P.items():
                tp = rd / "traces" / f"trace_{t}.json"
                if not tp.exists():
                    continue
                steps = json.load(open(tp, encoding="utf-8")).get("steps", [])
                per = defaultdict(lambda: dict(reads=Counter(), read_chars=0, peak=0, calls=0, skill_arg_err=0,
                                               edit_err=0, edits_ok=0))
                for s in steps:
                    au = (s.get("extra") or {}).get("author", "")
                    if not au.startswith("fixer"):
                        continue
                    b = per[au]
                    b["peak"] = max(b["peak"], (s.get("metrics") or {}).get("prompt_tokens") or 0)
                    obs = (s.get("observation") or {}).get("content") or ""
                    for tc in s.get("tool_calls") or []:
                        b["calls"] += 1
                        fn, args = tc.get("function_name"), tc.get("arguments") or {}
                        if fn == "read_file":
                            b["reads"][args.get("filepath") or args.get("path") or "?"] += 1
                            b["read_chars"] += len(obs)
                        if fn == "run_skill_script":
                            if "INVALID_ARGUMENTS" in obs or "is required" in obs:
                                b["skill_arg_err"] += 1
                                key = re.search(r"Argument '(\w+)' is required|error\\?\":\s*\\?\"([^\"\\]{0,60})", obs)
                                k = (key.group(1) or key.group(2)) if key else obs[:60]
                                errs[(arm_dir.name, k)] += 1; err_examples.setdefault(k, json.dumps(args)[:200])
                            elif "FileEditError" in obs or "ArgumentError" in obs:
                                b["edit_err"] += 1
                            elif '\\"status\\": \\"ok\\"' in obs and "edit.py" in json.dumps(args):
                                b["edits_ok"] += 1
                outcome = "crashed" if x["crash"] else ("solved" if x["ok"] else "failed")
                for au, b in per.items():
                    rr = sum(n - 1 for n in b["reads"].values() if n > 1)
                    A = agg[(arm_dir.name, outcome)]
                    for k, v in (("reads", sum(b["reads"].values())), ("re-reads", rr), ("read_kchars", b["read_chars"] / 1000),
                                 ("peak_prompt_k", b["peak"] / 1000), ("calls", b["calls"]), ("skill_arg_err", b["skill_arg_err"]),
                                 ("edit_err", b["edit_err"]), ("edits_ok", b["edits_ok"]), ("peak>=24k", b["peak"] >= 24000)):
                        A[k].append(v)
print(f"{'arm':13s} {'outcome':8s} {'branches':>8s} " + " ".join(f"{k:>13s}" for k in
      ("reads", "re-reads", "read_kchars", "peak_prompt_k", "calls", "skill_arg_err", "edit_err", "edits_ok", "peak>=24k")))
for (arm, oc), A in sorted(agg.items()):
    n = len(A["reads"])
    print(f"{arm:13s} {oc:8s} {n:8d} " + " ".join(f"{sum(A[k]) / n:13.2f}" for k in
          ("reads", "re-reads", "read_kchars", "peak_prompt_k", "calls", "skill_arg_err", "edit_err", "edits_ok", "peak>=24k")))
print("\nrun_skill_script argument errors:", errs.most_common(8))
for k, v in list(err_examples.items())[:4]:
    print("  e.g.", k, "->", v)
