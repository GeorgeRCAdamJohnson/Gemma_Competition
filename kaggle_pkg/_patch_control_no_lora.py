"""Runner option control_no_lora (prompt_compare only): the 'control' arm runs the fixer on the base model, the 'rule'
arm on the adapter. Route checks, routing audit, verified-solve definition, summary and results table follow the arm."""
from pathlib import Path

p = Path("kaggle_pkg/tool_lora_runner.py")
s = p.read_text(encoding="utf-8")
pairs = [
    ("swing_repeat=False, prompt_compare=False, cohort_repeat=False, cohort_lora=False):",
     "swing_repeat=False, prompt_compare=False, cohort_repeat=False, cohort_lora=False, control_no_lora=False):"),
    ('    if cohort_lora and not cohort_repeat:\n',
     '    if control_no_lora and not prompt_compare:\n        raise ValueError("control_no_lora requires prompt_compare")\n'
     '    if cohort_lora and not cohort_repeat:\n'),
    ("            expected_fixer = ((adapter_name if cohort_lora else MODEL) if cohort_repeat else\n",
     "            expected_fixer = (MODEL if (control_no_lora and arm == \"control\") else\n"
     "                              (adapter_name if cohort_lora else MODEL) if cohort_repeat else\n"),
    ("                fixer_model=((adapter_name if cohort_lora else MODEL) if cohort_repeat else\n",
     "                fixer_model=(MODEL if (control_no_lora and arm == \"control\") else\n"
     "                             (adapter_name if cohort_lora else MODEL) if cohort_repeat else\n"),
    ("def summarize_prompt_compare(task_ids, records, rounds):",
     "def summarize_prompt_compare(task_ids, records, rounds, base_arms=()):"),
    ('            solves = sum(verified_solve(r, arm="adapter") for r in rows)\n            entry[arm] = {"attempts"',
     '            solves = sum(verified_solve(r, arm="base" if arm in base_arms else "adapter") for r in rows)\n'
     '            entry[arm] = {"attempts"'),
    ("def results_table(records, *, pooled=None, adapter_arms=()):",
     "def results_table(records, *, pooled=None, adapter_arms=(), base_arms=()):"),
    ('        definition = "adapter" if arm != "base" or arm in adapter_arms else "base"',
     '        definition = "base" if arm in base_arms else ("adapter" if arm != "base" or arm in adapter_arms else "base")'),
    ("summarize_prompt_compare(task_ids, records, rounds) if prompt_compare else",
     "summarize_prompt_compare(task_ids, records, rounds, base_arms=(\"control\",) if control_no_lora else ()) if prompt_compare else"),
    ('results_table(records, adapter_arms=("base",) if cohort_lora else ())',
     'results_table(records, adapter_arms=("base",) if cohort_lora else (), base_arms=("control",) if control_no_lora else ())'),
]
for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"anchor count {s.count(old)}: {old!r}")
    s = s.replace(old, new, 1)
compile(s, str(p), "exec")
p.write_text(s, encoding="utf-8")
print("ok")
