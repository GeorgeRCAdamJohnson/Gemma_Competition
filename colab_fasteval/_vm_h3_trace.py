# Runs ON the GPU VM: for finished H3 tasks fastapi_14463 / fastapi_14492, print each branch's edit calls (args summary,
# status, check verdict head) and the selector line, plus the submitted patch.
import glob, json, re
print("DEBUG_GLOB", glob.glob("/content/ab/H3_parallel/round_*/traces/trace_fastapi_144*.json"))
for task in ("fastapi_14463", "fastapi_14492"):
    for tr in glob.glob(f"/content/ab/H3_parallel/round_*/traces/trace_{task}.json"):
        t = json.load(open(tr))
        print("=" * 90, "\n", tr.split("/")[4], task)
        for s in t["steps"]:
            a = (s.get("extra") or {}).get("author") or ""
            o = s.get("observation") or {}
            try:
                outer = json.loads(o.get("content", "{}")) if isinstance(o, dict) else {}
            except Exception:
                outer = {}
            for c in s.get("tool_calls") or []:
                if c["function_name"] != "run_skill_script":
                    continue
                args = c.get("arguments") or {}
                out = str(outer.get("stdout", ""))
                if a.startswith("fixer"):
                    try:
                        inner = json.loads(out.strip().splitlines()[-1])
                    except Exception:
                        inner = {"raw": (out or json.dumps(outer))[:200]}
                    aa = args.get("args") if isinstance(args.get("args"), dict) else {}
                    print(f"  {a}: edit {aa.get('path')} old={json.dumps(aa.get('old_string'))[:70]} new={json.dumps(aa.get('new_string'))[:90]}")
                    print(f"      -> {inner.get('status')} {inner.get('strategy', '')} {inner.get('error_message', '')[:150]} | check: {str(inner.get('check', ''))[:140]}")
                else:
                    print(f"  {a}: {out[:150]}")
            if a.startswith("fixer") and (s.get("extra") or {}).get("event_type") == "final":
                print(f"  {a} FINAL: {(s.get('message') or '')[:120]}")
        p = tr.replace(f"traces/trace_{task}.json", f"patches/{task}.patch")
        try:
            print("  PATCH:\n" + open(p).read()[:1200])
        except OSError:
            print("  no patch")
