"""summarize_cohort: count verified solves with the adapter definition when the cohort fixer runs on the LoRA."""
from pathlib import Path

p = Path("kaggle_pkg/tool_lora_runner.py")
s = p.read_text(encoding="utf-8")
pairs = [
    ("def summarize_cohort(task_ids, records, rounds):", "def summarize_cohort(task_ids, records, rounds, lora=False):"),
    ('"verified_solves": sum(verified_solve(r, arm="base") for r in started if r["id"] == t)}',
     '"verified_solves": sum(verified_solve(r, arm="adapter" if lora else "base")\n'
     '                                       for r in started if r["id"] == t)}'),
    ('"experiment": f"single base-fixer arm (no LoRA), {len(task_ids)} tasks x {rounds} rounds, "',
     '"experiment": f"single {\'LoRA\' if lora else \'base\'}-fixer arm, {len(task_ids)} tasks x {rounds} rounds, "'),
    ("summarize_cohort(task_ids, records, rounds) if cohort_repeat else",
     "summarize_cohort(task_ids, records, rounds, lora=cohort_lora) if cohort_repeat else"),
]
for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"anchor count {s.count(old)}: {old}")
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
compile(s, str(p), "exec")
print("ok")
