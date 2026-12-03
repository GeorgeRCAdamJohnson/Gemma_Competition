#!/usr/bin/env bash
# A/B-round fixes: (1) a docs-only edit is KEPT (not undone) and becomes the selected candidate when nothing else exists;
# (2) an edit whose anchor was changed by the branch's own earlier edit gets the stale-read hint; read.py shows the copy.
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || { python3 -m venv --without-pip /tmp/bokvenv && /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest > /dev/null; }
SKA="$B/arms_hyb/H3_parallel/skills"
fail=0
check() { if eval "$2"; then echo "  PASS $1"; else echo "  FAIL $1"; fail=1; fi; }
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$R/tests" "$R/docs" "$T/tmp"
printf 'def f(x):\n    if x:\n        return 1\n    return 0\n' > "$R/pkg/m.py"; touch "$R/pkg/__init__.py"
printf 'from pkg.m import f\n\n\ndef test_f():\n    assert f(1) == 1\n' > "$R/tests/test_m.py"
printf '# Title\n\nLicensed under MIT.\n' > "$R/docs/index.md"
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
out=$(run bok-c1 scripts/edit.py --path docs/index.md --old_string 'Licensed under MIT.' --new_string 'Licensed under the MIT license.')
echo "  docs edit: $(echo "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("check","")[:140])')"
check "docs-only edit kept (not undone)" 'grep -q "the MIT license" "$R/_c1/docs/index.md"'
g=$(run bok scripts/gate_c1.py | head -1); echo "  gate1: $g"
out=$(run bok scripts/choose.py); echo "  ${out:0:120}"
check "docs edit reaches the root via the selector" 'grep -q "the MIT license" "$R/docs/index.md"'
# (2) stale anchor
out=$(run bok-c2 scripts/edit.py --path pkg/m.py --old_string '    if x:
        return 1' --new_string '    if x is not None and x:
        return 1')
out=$(run bok-c2 scripts/edit.py --path pkg/m.py --old_string '    if x:
        return 1
    return 0' --new_string '    if x:
        return 2
    return 0')
echo "  stale: ${out:0:200}"
check "stale anchor gets the read-your-copy hint" 'echo "$out" | grep -q "scripts/read.py"'
out=$(run bok-c2 scripts/read.py --path pkg/m.py)
check "read.py shows the copy with the edit" 'echo "$out" | grep -q "x is not None"'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
