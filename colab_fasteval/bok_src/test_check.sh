#!/usr/bin/env bash
# In-branch check: a bad edit gets REJECTED and is UNDONE (copy back to original); ACCEPTED does not tell the fixer to
# stop; a two-edit fix lands both edits; the gate reuses the cached verdict; the selector applies the fix.
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || { python3 -m venv --without-pip /tmp/bokvenv && /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest > /dev/null; }
SKA="$B/arms_hyb/H3_parallel/skills"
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
chk() { python3 -c 'import json,sys; print(json.load(sys.stdin).get("check",""))'; }
out=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a * b' --new_string 'return a * b + 1')
c=$(echo "$out" | chk); echo "  bad edit check: ${c:0:150}"
check "bad edit REJECTED with the failing test" 'echo "$c" | grep -q REJECTED && echo "$c" | grep -q test_mul'
check "rejected edit was UNDONE in the copy" 'grep -q "return a \* b$" "$R/_c1/pkg/calc.py"'
out=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'return a - b' --new_string 'return a + b')
c=$(echo "$out" | chk); echo "  good edit check: ${c:0:160}"
check "ACCEPTED does not tell the fixer to reply DONE now" 'echo "$c" | grep -q ACCEPTED && ! echo "$c" | grep -q "reply DONE now"'
out=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string 'def mul(a, b):' --new_string 'def mul(a, b):  # product')
check "second edit of a two-edit fix lands" 'grep -q "# product" "$R/_c1/pkg/calc.py" && grep -q "return a + b" "$R/_c1/pkg/calc.py"'
g=$(run bok scripts/gate_c1.py | head -1); echo "  gate1: $g"
check "gate accepts" 'echo "$g" | grep -q ACCEPTED'
out=$(run bok scripts/choose.py); echo "  ${out:0:120}"
check "selector applies both edits to root" 'grep -q "return a + b" "$R/pkg/calc.py" && grep -q "# product" "$R/pkg/calc.py"'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
