"""results_table: arms listed in adapter_arms use the adapter verified definition (cohort_lora names its arm 'base')."""
from pathlib import Path

p = Path("kaggle_pkg/tool_lora_runner.py")
s = p.read_text(encoding="utf-8")
pairs = [
    ("def results_table(records, *, pooled=None):", "def results_table(records, *, pooled=None, adapter_arms=()):"),
    ('solves = sum(verified_solve(r, arm="adapter" if arm != "base" else "base") for r in group)',
     'solves = sum(verified_solve(r, arm=definition) for r in group)'),
    ('                record, arm="adapter" if arm != "base" else "base")',
     '                record, arm=definition)'),
    ('        rows = [r for r in started if r.get("arm", "adapter") == arm]\n        groups = {}',
     '        rows = [r for r in started if r.get("arm", "adapter") == arm]\n'
     '        definition = "adapter" if arm != "base" or arm in adapter_arms else "base"\n        groups = {}'),
    ('print("RESULTS_TABLE\\n" + results_table(records), flush=True)',
     'print("RESULTS_TABLE\\n" + results_table(records, adapter_arms=("base",) if cohort_lora else ()), flush=True)'),
]
for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"anchor count {s.count(old)}: {old!r}")
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
compile(s, str(p), "exec")
print("ok")
