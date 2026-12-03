#!/usr/bin/env bash
# Offline end-to-end test of the bok scripts (setup -> gates -> choose) on a toy repo shaped like a task sandbox.
# Scripts run as ADK runs them: materialized in a temp dir, cwd = that dir, PYTHONPATH = repo root (subprocess sandbox),
# HOME = per-task tmp. SK = scripts dir to test (default: this dir).
set -u
SK="${SK:-$(cd "$(dirname "$0")" && pwd)}"
fail=0
check() { if eval "$2"; then echo "  PASS $1"; else echo "  FAIL $1"; fail=1; fi; }

mkrepo() {
  T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$R/tests" "$T/tmp"
  printf 'def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n' > "$R/pkg/calc.py"
  touch "$R/pkg/__init__.py"
  printf 'from pkg.calc import add, mul\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n' > "$R/tests/test_calc.py"
  (cd "$R" && git init -q && git config user.email t@t && git config user.name t && git add -A && git commit -qm base \
     && git tag _swegemma_baseline)
  echo "# harness conftest" > "$R/conftest.py"   # untracked harness file
  RUN="$T/run"; mkdir -p "$RUN/scripts"; cp "$SK"/*.py "$RUN/scripts/"
  for i in 1 2 3; do printf "import os\nimport runpy\nos.environ['BOK_BRANCH'] = '%s'\nrunpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bok_gate.py'), run_name='__main__')\n" $i > "$RUN/scripts/gate_c$i.py"; done
}
script() { (cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 -c "import runpy,sys; sys.argv=['$1']; runpy.run_path('$1', run_name='__main__')"); }
fix_ok()  { sed -i 's/return a - b/return a + b/' "$1/pkg/calc.py"; }
fix_bad() { sed -i 's/return a \* b/return a * b + 1/' "$1/pkg/calc.py"; }
rootdiff() { (cd "$R" && git add -N . && git diff --name-only _swegemma_baseline | grep -v "^conftest.py$"); }

echo "== case A: setup hides root; b1, b2 correct (same), b3 breaks test_mul"
mkrepo
out=$(script scripts/setup.py); echo "  $out"
check "copies exist" '[ -d "$R/_c1" ] && [ -d "$R/_c2" ] && [ -d "$R/_c3" ]'
check "root source hidden" '[ ! -e "$R/pkg/calc.py" ] && [ ! -e "$R/tests/test_calc.py" ]'
check "harness conftest kept in root and copied" '[ -f "$R/conftest.py" ] && [ -f "$R/_c2/conftest.py" ]'
fix_ok "$R/_c1"; fix_ok "$R/_c2"; fix_ok "$R/_c3"; fix_bad "$R/_c3"
for i in 1 2 3; do echo "  gate$i: $(script scripts/gate_c$i.py | head -1)"; done
check "b3 rejected" 'grep -q REJECTED "$T/tmp/.bok/cand_3.json"'
check "no provisional while hidden" '[ ! -f "$T/tmp/.bok/provisional.json" ]'
out=$(script scripts/choose.py); echo "  $out"
check "chose an agreeing accepted branch" 'echo "$out" | grep -q "2 of 2 accepted candidates agree"'
check "root restored with the correct fix" 'grep -q "return a + b" "$R/pkg/calc.py" && grep -q "return a \* b$" "$R/pkg/calc.py" && [ -f "$R/tests/test_calc.py" ]'
check "root diff = only the fix" '[ "$(rootdiff | tr "\n" " ")" = "pkg/calc.py " ]'

echo "== case B: root hidden; fixer 1 WRITES pkg/calc.py at the root path; b2 correct; b3 nothing"
mkrepo
script scripts/setup.py > /dev/null
cp "$R/_c1/pkg/calc.py" "$R/pkg_tmp.py"; mkdir -p "$R/pkg"; mv "$R/pkg_tmp.py" "$R/pkg/calc.py"; fix_ok "$R"
fix_ok "$R/_c2"
echo "  gate1: $(script scripts/gate_c1.py | head -1)"
check "stray root file moved into _c1" 'grep -q "a + b" "$R/_c1/pkg/calc.py" && [ ! -e "$R/pkg/calc.py" ]'
echo "  gate2: $(script scripts/gate_c2.py | head -1)"
echo "  gate3: $(script scripts/gate_c3.py | head -1)"
out=$(script scripts/choose.py); echo "  $out"
check "root restored with the fix" 'grep -q "return a + b" "$R/pkg/calc.py" && [ "$(rootdiff | tr "\n" " ")" = "pkg/calc.py " ]'

echo "== case C: all rejected -> lowest score kept; stray new root file removed"
mkrepo
script scripts/setup.py > /dev/null
fix_bad "$R/_c1"; fix_bad "$R/_c2"
echo "x = 1" > "$R/scratch_by_fixer.py"
for i in 1 2 3; do script scripts/gate_c$i.py > /dev/null; done
out=$(script scripts/choose.py); echo "  $out"
check "a rejected candidate was put in root" 'grep -q "a \* b + 1" "$R/pkg/calc.py"'
check "root diff has no strays" '! rootdiff | grep -q scratch'
check "always asks to submit" 'echo "$out" | grep -q "Call submit_patch now"'

echo "== case D: setup never ran; fixer 1 edited the ROOT"
mkrepo
fix_ok "$R"
out=$(script scripts/gate_c1.py | head -1); echo "  gate1: $out"
check "gate made copies without hiding" '[ -d "$R/_c1" ] && [ -d "$R/_c3" ]'
check "root edit judged as branch 1" 'echo "$out" | grep -q "ACCEPTED" && echo "$out" | grep -q "moved into it"'
script scripts/gate_c2.py > /dev/null; script scripts/gate_c3.py > /dev/null
out=$(script scripts/choose.py); echo "  $out"
check "root ends with the fix" 'grep -q "return a + b" "$R/pkg/calc.py" && [ "$(rootdiff | tr "\n" " ")" = "pkg/calc.py " ]'

echo "== case E: setup runs twice (LoopAgent); branch 3 unfinished but has an edit"
mkrepo
script scripts/setup.py > /dev/null; out=$(script scripts/setup.py); echo "  $out"
check "second setup is harmless" '[ ! -e "$R/pkg/calc.py" ] && [ -d "$R/_c3" ]'
fix_bad "$R/_c1"; script scripts/gate_c1.py > /dev/null
fix_ok "$R/_c3"
out=$(script scripts/choose.py); echo "  $out"
check "rejected b1 (score 1) beats unverified b3 (2000)" 'grep -q "a \* b + 1" "$R/pkg/calc.py"'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
