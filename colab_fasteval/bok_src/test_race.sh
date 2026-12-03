#!/usr/bin/env bash
# Three branches call their edit script at the same moment in a fresh repo (no setup agent): copies must be created
# once, each edit must land in its own copy, the root must stay clean. SKA = the arm's skills dir.
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$T/tmp"
printf 'def add(a, b):\n    return a - b\n' > "$R/pkg/calc.py"
(cd "$R" && git init -q && git config user.email t@t && git config user.name t && git add -A && git commit -qm b && git tag _swegemma_baseline)
for i in 1 2 3; do
  ( RUN=$(mktemp -d); mkdir -p "$RUN/scripts"; cp "$SKA/bok-c$i/scripts/"*.py "$RUN/scripts/"
    cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 - scripts/edit.py --path pkg/calc.py --old_string "return a - b" \
      --new_string "return a + b  # b$i" <<'EOF' > "$T/out$i.txt" 2>&1
import runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
EOF
  ) &
done
wait
fail=0
for i in 1 2 3; do
  if grep -q '"status": "ok"' "$T/out$i.txt" && grep -q "# b$i" "$R/_c$i/pkg/calc.py"; then echo "  PASS branch $i edit landed in _c$i"
  else echo "  FAIL branch $i: $(head -c 300 "$T/out$i.txt")"; fail=1; fi
done
if grep -q "a - b" "$R/pkg/calc.py"; then echo "  PASS root untouched"; else echo "  FAIL root changed"; fail=1; fi
n=$(cd "$R" && git worktree list | wc -l); echo "  worktrees: $n (want 4)"; [ "$n" = 4 ] || fail=1
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
