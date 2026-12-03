"""Add lora_probe mode to tool_lora_runner.run(): start the 4 servers with per-GPU variants
(gpu0 default, gpu1 --no-enable-prefix-caching, gpu2 --enforce-eager, gpu3 both), then measure how often a request
addressed to the adapter actually carries the adapter's effect, alone and under concurrent mixed load. No tasks run.
Requires prompt_compare-style arguments (lane_mode, adapter repair_decisions_v1)."""
from pathlib import Path

p = Path("kaggle_pkg/tool_lora_runner.py")
s = p.read_text(encoding="utf-8")
PROBE = r'''

LORA_PROBE_VARIANTS = {0: [], 1: ["--no-enable-prefix-caching"], 2: ["--enforce-eager"],
                       3: ["--no-enable-prefix-caching", "--enforce-eager"]}


def lora_probe(servers, adapter_name, work):
    """For each lane: (1) sequential idle: 24 prompts (12 short, 12 long with a shared ~1.5k-token prefix), each sent
    base, adapter, adapter, base at temperature 0 with first-token top-5 logprobs; (2) concurrent: 3 waves of 12
    simultaneous requests (6 base + 6 adapter, shuffled) on the long prompts. An adapter response is 'applied' when
    its max top-token logprob gap to the same prompt's base response exceeds 1e-3; 'reproducible' when the two
    sequential adapter responses agree exactly."""
    rng = random.Random(0)
    prefix = ("You are reviewing a Python repository. " + " ".join(
        f"Module m{i} defines helper h{i}(x) that returns x plus {i} and is imported by the router." for i in range(120)))
    shorts = [f"Fix the bug number {i}: the function returns None instead of" for i in range(12)]
    longs = [prefix + f" Task {i}: the parser drops the header named field_{i}. The faulty file is" for i in range(12)]

    def ask(server, model, prompt):
        r = request(server.base_url, "/completions", {"model": model, "prompt": prompt, "temperature": 0,
                                                        "seed": 0, "max_tokens": 1, "logprobs": 5})
        return r["choices"][0]["logprobs"]["top_logprobs"][0]

    def gap(a, b):
        common = set(a) & set(b)
        g = max((abs(a[t] - b[t]) for t in common), default=0.0)
        return max(g, 1.0) if set(a) != set(b) else g

    out = {}

    def lane(gpu):
        server = servers[gpu]
        seq = []
        for kind, prompts in (("short", shorts), ("long", longs)):
            for pr in prompts:
                b1 = ask(server, MODEL, pr)
                a1 = ask(server, adapter_name, pr)
                a2 = ask(server, adapter_name, pr)
                b2 = ask(server, MODEL, pr)
                seq.append({"kind": kind, "base_repro": b1 == b2, "adapter_repro": a1 == a2,
                            "gap1": gap(a1, b1), "gap2": gap(a2, b1)})
        base_ref = {pr: ask(server, MODEL, pr) for pr in longs}
        conc = []
        for wave in range(3):
            jobs = [(MODEL, pr) for pr in rng.sample(longs, 6)] + [(adapter_name, pr) for pr in rng.sample(longs, 6)]
            rng.shuffle(jobs)
            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                res = list(pool.map(lambda j: (j, ask(server, *j)), jobs))
            for (model, pr), lp in res:
                conc.append({"wave": wave, "model": "adapter" if model == adapter_name else "base",
                             "gap_to_base": gap(lp, base_ref[pr])})
        applied = [g for x in seq for g in (x["gap1"], x["gap2"])]
        ca = [x["gap_to_base"] for x in conc if x["model"] == "adapter"]
        cb = [x["gap_to_base"] for x in conc if x["model"] == "base"]
        out[gpu] = {
            "variant": LORA_PROBE_VARIANTS[gpu],
            "sequential": {"adapter_requests": len(applied), "applied": sum(g > 1e-3 for g in applied),
                           "adapter_repro": sum(x["adapter_repro"] for x in seq), "base_repro": sum(x["base_repro"] for x in seq),
                           "n_prompts": len(seq),
                           "not_applied_by_kind": {k: sum((x["gap1"] <= 1e-3) + (x["gap2"] <= 1e-3) for x in seq if x["kind"] == k)
                                                   for k in ("short", "long")},
                           "median_gap": sorted(applied)[len(applied) // 2]},
            "concurrent": {"adapter_requests": len(ca), "applied": sum(g > 1e-3 for g in ca),
                           "base_requests": len(cb), "base_matching_ref": sum(g <= 1e-3 for g in cb)},
            "raw_sequential": seq, "raw_concurrent": conc}
        print("LORA_PROBE", gpu, json.dumps({k: v for k, v in out[gpu].items() if not k.startswith("raw")}), flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lane, range(4)))
    save(work / "lora_probe.json", out)
    return out
'''
anchor = "\ndef logprob_effect(responses, *, adapter_name=ADAPTER):"
assert s.count(anchor) == 1
s = s.replace(anchor, PROBE + anchor, 1)

pairs = [
    ("cohort_lora=False, control_no_lora=False):", "cohort_lora=False, control_no_lora=False, lora_probe_only=False):"),
    ("                extra_args=[\"--served-model-name\", MODEL, \"2\"],\n",
     "                extra_args=[\"--served-model-name\", MODEL, \"2\"] + (LORA_PROBE_VARIANTS[gpu] if lora_probe_only else []),\n"),
    ("        phase = \"serving_gates\"\n",
     "        phase = \"serving_gates\"\n"
     "        if lora_probe_only:\n"
     "            result = lora_probe(servers, adapter_name, work)\n"
     "            print(\"LORA_PROBE_DONE\", json.dumps({g: {\"seq\": [r[\"sequential\"][\"applied\"], r[\"sequential\"][\"adapter_requests\"]],\n"
     "                                                     \"conc\": [r[\"concurrent\"][\"applied\"], r[\"concurrent\"][\"adapter_requests\"]],\n"
     "                                                     \"variant\": r[\"variant\"]} for g, r in result.items()}), flush=True)\n"
     "            return result\n"),
]
for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"anchor count {s.count(old)}: {old[:60]!r}")
    s = s.replace(old, new, 1)
compile(s, str(p), "exec")
p.write_text(s, encoding="utf-8")
print("ok")
