#!/usr/bin/env bash
# H3P (PROV_CHECK), against arms_h3l/H3P_parallel: H3's in-branch retry is unchanged (reject -> undo, fixer keeps going,
# no 'DONE: rejected'), but an ACCEPTED check puts the diff in the root at once and keeps it updated; a second branch
# does not take over the root; the gate does not rescue the provisional; the selector leaves one copy of the fix.
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || { python3 -m venv --without-pip /tmp/bokvenv && /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest > /dev/null; }
SKA="$B/arms_h3l/H3P_parallel/skills"
fail=0
check() { if eval "$2"; then echo "  PASS $1"; else echo "  FAIL $1"; fail=1; fi; }
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$R/tests" "$T/tmp"
printf 'def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n' > "$R/pkg/calc.py"; touch "$R/pkg/__init__.py"
printf 'from pkg.calc import add, mul\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n' > "$R/tests/test_calc.py"
(cd "$R" && git init -q && git config user.email t@t && git config user.name t && git add -A && git commit -qm b && git tag _swegemma_baseline)
run() {
  local sk="$1" s="$2"; shift 2
  local RUN; RUN=$(mktemp -d); mkdir -p "$RUN/scripts"; cp "$SKA/$sk/scripts/"*.py "$RUN/scripts/"
  (cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 - "$s" "$@" <<'EOF'
import runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
EOF
)
}
chk() { python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("check","") or d.get("message",""))'; }
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a * b' --new_string 'return a * b + 1' | chk)
check "bad edit REJECTED + undone, H3 wording (no DONE: rejected)" 'echo "$c" | grep -q REJECTED && echo "$c" | grep -q "UNDONE" && ! echo "$c" | grep -q "DONE: rejected" && grep -q "return a \* b$" "$R/_c1/pkg/calc.py"'
check "root untouched after a reject" '[ -z "$(cd "$R" && git diff _swegemma_baseline -- pkg)" ]'
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a - b' --new_string 'return a + b' | chk)
check "good edit ACCEPTED and in the root at once" 'echo "$c" | grep -q ACCEPTED && grep -q "return a + b" "$R/pkg/calc.py"'
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'def mul(a, b):' --new_string 'def mul(a, b):  # product' | chk)
check "second accepted edit updates the root once" 'grep -q "return a + b" "$R/pkg/calc.py" && [ "$(grep -c "# product" "$R/pkg/calc.py")" = 1 ]'
g=$(run bok scripts/gate_c1.py); echo "  gate1: $(echo "$g" | head -1)"
check "gate 1 accepts (H3 output format)" 'echo "$g" | head -1 | grep -q ACCEPTED && echo "$g" | grep -q "Gate 1 done"'
c=$(run bok-c2 scripts/edit.py --path pkg/calc.py --old_string 'return a - b' --new_string 'return b + a' | chk)
check "branch 2 accepted; root still branch 1's" 'echo "$c" | grep -q ACCEPTED && grep -q "return a + b" "$R/pkg/calc.py" && ! grep -q "return b + a" "$R/pkg/calc.py"'
g=$(run bok scripts/gate_c2.py | head -1)
check "gate 2 judges its own copy, no rescue of the root fix" 'echo "$g" | grep -q ACCEPTED && ! echo "$g" | grep -q "moved into it" && grep -q "return b + a" "$R/_c2/pkg/calc.py"'
out=$(run bok scripts/choose.py); echo "  ${out:0:140}"
check "selector leaves exactly one fix in the root" '[ "$(grep -c "return" "$R/pkg/calc.py")" = 2 ]'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
