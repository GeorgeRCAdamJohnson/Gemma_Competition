"""Finish the cohort_lora runner edit: cohort_repeat may run the fixer on the adapter (expected route, phase, audit)."""
from pathlib import Path

p = Path("kaggle_pkg/tool_lora_runner.py")
s = p.read_text(encoding="utf-8")
pairs = [
    ("expected_fixer = (MODEL if cohort_repeat else", "expected_fixer = ((adapter_name if cohort_lora else MODEL) if cohort_repeat else"),
    ('phase = ("cohort_repeat_base_fixer_32k" if cohort_repeat else',
     'phase = (("cohort_repeat_lora_fixer_32k" if cohort_lora else "cohort_repeat_base_fixer_32k") if cohort_repeat else'),
    ("fixer_model=(MODEL if cohort_repeat else", "fixer_model=((adapter_name if cohort_lora else MODEL) if cohort_repeat else"),
]
for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"anchor count {s.count(old)}: {old}")
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("ok")
