---
name: submit-gate
description: Checks the current edit in /workspace before submitting. Run scripts/check.py; it prints ACCEPTED or REJECTED with the first failure.
---
Run `scripts/check.py` with no arguments. It checks the changed source files and runs existing tests for the edited modules. It compares test failures with the original code, and rejects an incomplete pytest run rather than treating it as a pass. If the original run is incomplete, it reports that the comparison is inconclusive.
- `ACCEPTED ...` -> submit.
- `REJECTED ...` -> fix the source (never the tests) and run it again.
