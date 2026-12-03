#!/usr/bin/env bash
# Install pytest into /tmp/bokvenv (from local wheels) and run test_bok.sh with that python first on PATH.
set -e
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || python3 -m venv --without-pip /tmp/bokvenv
/tmp/bokvenv/bin/python -c 'import pytest' 2>/dev/null || /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest
export PATH="/tmp/bokvenv/bin:/usr/bin:/bin"
python3 -c 'import pytest; print("pytest", pytest.__version__)'
cd colab_fasteval/bok_src
sed -i 's/\r$//' test_bok.sh
SK=${SK:-} bash test_bok.sh
