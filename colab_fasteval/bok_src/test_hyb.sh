#!/usr/bin/env bash
# Offline tests for the hybrid edit script and quorum stop. SKA = the arm's skills dir (H3).
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
fail=0
check() { if eval "$2"; then echo "  PASS $1"; else echo "  FAIL $1"; fail=1; fi; }
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$R/tests" "$T/tmp"
printf 'def add(a, b):\n    """Add two numbers."""\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n' > "$R/pkg/calc.py"; touch "$R/pkg/__init__.py"
printf 'from pkg.calc import add, mul\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n\n\ndef test_add():\n    assert add(2, 3) == 5\n' > "$R/tests/test_calc.py"
(cd "$R" && git init -q && git config user.email t@t && git config user.name t && git add -A && git commit -qm b && git tag _swegemma_baseline)
run() {  # run <skill> <script> [args...]
  local sk="$1" s="$2"; shift 2
  local RUN; RUN=$(mktemp -d); mkdir -p "$RUN/scripts"; cp "$SKA/$sk/scripts/"*.py "$RUN/scripts/"
  (cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 - "$s" "$@" <<'EOF'
import runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
EOF
)
}
out=$(run bok-c1 scripts/edit.py --path pkg/calc.py --old_string '    """Add two number."""
    return a - b' --new_string '    """Add two numbers."""
    return a + b'); echo "  fuzzy: ${out:0:110}"
check "fuzzy edit (one-letter typo) applied" 'echo "$out" | grep -q fuzzy && grep -q "return a + b" "$R/_c1/pkg/calc.py"'
out=$(run bok-c2 scripts/edit.py --path pkg/calc.py --old_string 'return compute(a, b) + offset' --new_string 'x'); echo "  miss: ${out:0:160}"
check "miss shows closest lines" 'echo "$out" | grep -q "Closest text"'
out=$(run bok-c2 scripts/edit.py --path pkg/calc.py --old_string 'return a - b' --new_string 'return a + b'); echo "  edit2: ${out:0:80}"
for i in 1 2; do printf "import os\nimport runpy\nos.environ['BOK_BRANCH'] = '%s'\nrunpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bok_gate.py'), run_name='__main__')\n" $i > /dev/null; done
g1=$(run bok scripts/gate_c1.py | head -1); g2=$(run bok scripts/gate_c2.py | head -1); echo "  gate1: $g1"; echo "  gate2: $g2"
check "both gates accept" 'echo "$g1" | grep -q ACCEPTED && echo "$g2" | grep -q ACCEPTED'
out=$(run bok-c3 scripts/edit.py --path pkg/calc.py --old_string 'return a * b' --new_string 'return b * a'); echo "  b3 edit after quorum: ${out:0:140}"
check "branch 3 edit told to STOP" 'echo "$out" | grep -q STOP'
g3=$(run bok scripts/gate_c3.py | head -1); echo "  gate3: $g3"
check "gate 3 skipped" 'echo "$g3" | grep -q SKIPPED'
out=$(run bok scripts/choose.py); echo "  ${out:0:150}"
check "selector picks the agreeing pair" 'echo "$out" | grep -q "2 of 2 accepted" && grep -q "return a + b" "$R/pkg/calc.py"'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
