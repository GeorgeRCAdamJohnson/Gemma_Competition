#!/usr/bin/env bash
# Replays the escape-bug edits from smokes 5-6 against the fixed edit script on small repro files.
set -u
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || { python3 -m venv --without-pip /tmp/bokvenv && /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest > /dev/null; }
fail=0
check() { if eval "$2"; then echo "  PASS $1"; else echo "  FAIL $1"; fail=1; fi; }
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R/pkg" "$T/tmp"
cat > "$R/pkg/mod.py" <<'EOF'
import inspect
from collections.abc import Sequence

URLS = [
    r"(?P<url>(file|https|http)://[-0-9a-zA-Z$_+!`(),.?/;:&=%#]*)",
]


def f(x):
    """Doc.

    Args:
        x (int): value. Defaults to None.
    """
    return x
EOF
(cd "$R" && git init -q && git config user.email t@t && git config user.name t && git add -A && git commit -qm b && git tag _swegemma_baseline)
# test bok_src/tools.py in a scratch copy of the branch scripts (never write into an arm: this line used to overwrite
# arms_hyb/H3_parallel/.../tools.py, the tested/submitted arm, 2026-11-30)
SK=$(mktemp -d); cp "$B/arms_hyb/H3_parallel/skills/bok-c1/scripts/"*.py "$SK/"; cp "$B/bok_src/tools.py" "$SK/tools.py"
run() {
  local RUN; RUN=$(mktemp -d); mkdir -p "$RUN/scripts"; cp "$SK"/*.py "$RUN/scripts/"
  (cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 - scripts/edit.py "$@" <<'EOF'
import runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
EOF
)
}
# 1) literal backslash-n in new_string (smoke 5 fastapi_14463 b2)
out=$(run --path pkg/mod.py --old_string 'from collections.abc import Sequence' --new_string 'import copy\nfrom collections.abc import Sequence')
echo "  1: ${out:0:120}"
check "escaped newline decoded" 'grep -q "^import copy$" "$R/_c1/pkg/mod.py" && python3 -c "import ast;ast.parse(open(\"$R/_c1/pkg/mod.py\").read())"'
# 2) escaped quotes in old and new (smoke 6 rich_3067 b3)
out=$(run --path pkg/mod.py --old_string '    r\"(?P<url>(file|https|http)://[-0-9a-zA-Z$_+!`(),.?/;:&=%#]*)\",' --new_string '    r\"(?P<url>(file|https|http)://[-0-9a-zA-Z$_+!`(),.?/;:&=%#~]*)\",')
echo "  2: ${out:0:120}"
check "escaped quotes decoded, file parses" 'grep -q "%#~]\*)\"," "$R/_c1/pkg/mod.py" && python3 -c "import ast;ast.parse(open(\"$R/_c1/pkg/mod.py\").read())"'
# 3) an edit that would break parsing is refused
out=$(run --path pkg/mod.py --old_string '    return x' --new_string '    return (x')
echo "  3: ${out:0:160}"
check "syntax-breaking edit refused" 'echo "$out" | grep -q "NOT applied" && grep -q "^    return x$" "$R/_c1/pkg/mod.py"'
# 4) fuzzy must not replace lines that differ (smoke 6 rich_3518 b3)
out=$(run --path pkg/mod.py --old_string '        x (int): value. Defaults to None.\n    \"\"\"\n        y (int): other. Defaults to 0.\n    \"\"\"' --new_string 'X')
echo "  4: ${out:0:140}"
check "loose fuzzy window refused" 'echo "$out" | grep -q "not found" && grep -q "x (int): value" "$R/_c1/pkg/mod.py"'
[ $fail = 0 ] && echo "ALL PASS" || echo "SOME FAILED"
