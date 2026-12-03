#!/usr/bin/env bash
# Offline test of the per-branch tool scripts (sh/read/edit/write) as ADK runs them: materialized in a temp dir,
# cwd = that dir, argv = ['scripts/<x>.py', '--key', 'value', ...], PYTHONPATH = repo root, HOME = per-task tmp.
# SKD = the branch skill's scripts dir (bok-c1), SKB = the shared bok scripts dir (setup/gate/choose).
set -u
fail=0
check() { if eval "$2"; then echo "  PASS $1"; else echo "  FAIL $1"; fail=1; fi; }
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$R/tests" "$T/tmp"
printf 'def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n' > "$R/pkg/calc.py"; touch "$R/pkg/__init__.py"
printf 'from pkg.calc import add, mul\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n' > "$R/tests/test_calc.py"
(cd "$R" && git init -q && git config user.email t@t && git config user.name t && git add -A && git commit -qm base && git tag _swegemma_baseline)
run() {  # run <dir-with-scripts> <script> [args...]
  local d="$1" s="$2"; shift 2
  local RUN; RUN=$(mktemp -d); mkdir -p "$RUN/scripts"; cp "$d"/*.py "$RUN/scripts/"
  (cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 - "$s" "$@" <<'EOF'
import runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
EOF
)
}
echo "== setup (HIDE False) then branch-1 tools"
echo "  $(run "$SKB" scripts/setup.py)"
check "root NOT hidden" '[ -f "$R/pkg/calc.py" ]'
out=$(run "$SKD" scripts/read.py --path pkg/calc.py); echo "  read: ${out:0:120}"
check "read plain path from copy" 'echo "$out" | grep -q "return a - b"'
out=$(run "$SKD" scripts/sh.py --cmd "grep -rn 'def add' . --include='*.py'"); echo "  sh: ${out:0:120}"
check "sh runs in copy (relative paths)" 'echo "$out" | grep -q "./pkg/calc.py"'
out=$(run "$SKD" scripts/sh.py --cmd "cd _c1 && pwd"); echo "  sh cd-strip: ${out:0:120}"
check "leading cd _c1 stripped" 'echo "$out" | grep -q "\"status\": \"ok\""'
out=$(run "$SKD" scripts/edit.py --path pkg/calc.py --old_string "    return a - b" --new_string "    return a + b"); echo "  edit: ${out:0:140}"
check "edit ok in copy" 'grep -q "a + b" "$R/_c1/pkg/calc.py"'
check "root untouched" 'grep -q "a - b" "$R/pkg/calc.py"'
check "other copy untouched" 'grep -q "a - b" "$R/_c2/pkg/calc.py"'
out=$(run "$SKD" scripts/edit.py --path _c2/pkg/calc.py --old_string "return a * b" --new_string "return b * a"); echo "  edit via other-copy path: ${out:0:100}"
check "other-copy path mapped into own copy" 'grep -q "b \* a" "$R/_c1/pkg/calc.py" && grep -q "a \* b" "$R/_c2/pkg/calc.py"'
out=$(run "$SKD" scripts/edit.py --path pkg/calc.py --old_string "def nothing" --new_string "x"); echo "  edit miss: ${out:0:100}"
check "missing anchor -> error" 'echo "$out" | grep -q "not found"'
out=$(run "$SKD" scripts/edit.py --path pkg/calc.py --old_string "def mul(a, b):
  return b * a" --new_string "def mul(a, b):
    return a * b"); echo "  edit flex: ${out:0:120}"
check "whitespace-flexible multi-line edit" 'echo "$out" | grep -q whitespace_flexible && grep -q "    return a \* b" "$R/_c1/pkg/calc.py"'
out=$(run "$SKD" scripts/write.py --path notes/x.txt --content "hi"); echo "  write: ${out:0:80}"
check "write lands in copy" '[ -f "$R/_c1/notes/x.txt" ] && [ ! -e "$R/notes/x.txt" ]'
rm -rf "$R/_c1/notes"
out=$(run "$SKD" scripts/sh.py --cmd "python3 -m pytest -q tests/test_calc.py 2>&1 | tail -1"); echo "  pytest in copy: ${out:0:120}"
check "tests run against the copy" 'echo "$out" | grep -q "passed"'
echo "== gate 1 + choose on the branch edit"
printf "import os\nimport runpy\nos.environ['BOK_BRANCH'] = '1'\nrunpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bok_gate.py'), run_name='__main__')\n" > "$T/gate_c1.py"
cp "$T/gate_c1.py" "$SKB/../gate_tmp_c1.py" 2>/dev/null || true
GD=$(mktemp -d); cp "$SKB"/*.py "$GD/"; cp "$T/gate_c1.py" "$GD/"
out=$(run "$GD" scripts/gate_c1.py | head -1); echo "  gate1: $out"
check "gate accepts branch 1" 'echo "$out" | grep -q ACCEPTED'
check "provisional patch in root (not hidden)" 'grep -q "a + b" "$R/pkg/calc.py"'
out=$(run "$GD" scripts/choose.py); echo "  ${out:0:160}"
check "root ends with branch 1 fix only" 'grep -q "a + b" "$R/pkg/calc.py" && [ "$(cd "$R" && git add -N . && git diff --name-only _swegemma_baseline | tr "\n" " ")" = "pkg/calc.py " ]'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
