#!/usr/bin/env bash
# H3L (FRESH) branch logic, against arms_h3l/H3L_parallel: a rejected check undoes the edit and ends the turn; the gate
# reports that failure as RETRY (not "no change"); an accepted check puts the diff in the root at once (provisional, so a
# crash elsewhere still leaves a patch) and keeps it updated for a two-edit fix; the gate replies FINISHED and later edits
# are refused; a second branch does not take over the root; the selector leaves exactly one copy of the chosen fix.
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || { python3 -m venv --without-pip /tmp/bokvenv && /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest > /dev/null; }
SKA="$B/arms_h3l/H3L_parallel/skills"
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
rootdiff() { (cd "$R" && git diff --stat _swegemma_baseline -- pkg | tail -1); }
# iteration 1: a bad edit
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a * b' --new_string 'return a * b + 1' | chk)
echo "  bad edit: ${c:0:140}"
check "bad edit REJECTED and the fixer is told to end its turn" 'echo "$c" | grep -q REJECTED && echo "$c" | grep -q "DONE: rejected"'
check "rejected edit UNDONE in the copy" 'grep -q "return a \* b$" "$R/_c1/pkg/calc.py"'
check "root untouched after a reject" '[ -z "$(rootdiff)" ]'
g=$(run bok scripts/gate_c1.py); echo "  gate1 (after reject): $(echo "$g" | tail -1 | cut -c1-140)"
check "gate replies RETRY with the test failure, not 'no change'" 'echo "$g" | tail -1 | grep -q "^Reply exactly: RETRY:" && echo "$g" | grep -q test_mul && ! echo "$g" | grep -q "no change"'
# iteration 2: a good two-edit fix
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a - b' --new_string 'return a + b' | chk)
echo "  good edit: ${c:0:100}"
check "good edit ACCEPTED" 'echo "$c" | grep -q ACCEPTED'
check "accepted diff is in the root at once (provisional)" 'grep -q "return a + b" "$R/pkg/calc.py"'
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'def mul(a, b):' --new_string 'def mul(a, b):  # product' | chk)
check "second accepted edit updates the root (both edits, once)" 'grep -q "return a + b" "$R/pkg/calc.py" && [ "$(grep -c "# product" "$R/pkg/calc.py")" = 1 ]'
g=$(run bok scripts/gate_c1.py); echo "  gate1: $(echo "$g" | tail -1)"
check "gate replies FINISHED on an accepted copy" 'echo "$g" | tail -1 | grep -qx "Reply exactly: FINISHED"'
# iteration 3: the branch is finished
c=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a + b' --new_string 'return b + a' | chk)
check "edit after FINISHED is refused" 'echo "$c" | grep -q FINISHED && grep -q "return a + b" "$R/_c1/pkg/calc.py"'
g=$(run bok scripts/gate_c1.py | tail -1)
check "gate stays FINISHED" '[ "$g" = "Reply exactly: FINISHED" ]'
# branch 2 is accepted with a different fix: the root stays branch 1's
c=$(run bok-c2 scripts/edit.py --path pkg/calc.py --old_string 'return a - b' --new_string 'return b + a' | chk)
check "branch 2 accepted" 'echo "$c" | grep -q ACCEPTED'
check "root still holds branch 1's fix (owner), not branch 2's" 'grep -q "return a + b" "$R/pkg/calc.py" && ! grep -q "return b + a" "$R/pkg/calc.py"'
g=$(run bok scripts/gate_c2.py | tail -1)
check "gate 2 FINISHED without rescuing branch 1's root fix" '[ "$g" = "Reply exactly: FINISHED" ] && grep -q "return b + a" "$R/_c2/pkg/calc.py"'
# selector
out=$(run bok scripts/choose.py); echo "  ${out:0:150}"
check "selector leaves exactly one copy of a fix in the root" '[ "$(grep -c "return" "$R/pkg/calc.py")" = 2 ] && (grep -q "return a + b" "$R/pkg/calc.py" || grep -q "return b + a" "$R/pkg/calc.py")'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
