#!/usr/bin/env bash
# Debug: which python3 does sh.py's bash see?
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
T=$(mktemp -d); R="$T/workspace"; mkdir -p "$R" "$T/tmp"; (cd "$R" && git init -q && touch a && git add a && git -c user.email=t@t -c user.name=t commit -qm b)
A=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval/arms_bok/K3_parallel/skills
RUN=$(mktemp -d); mkdir -p "$RUN/scripts"; cp $A/bok-c1/scripts/*.py "$RUN/scripts/"
cd "$RUN" && PYTHONPATH="$R" HOME="$T/tmp" python3 - scripts/sh.py --cmd 'which python3; echo $PATH; python3 -c "import sys; print(sys.prefix)"' <<'EOF'
import runpy, sys
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
EOF
