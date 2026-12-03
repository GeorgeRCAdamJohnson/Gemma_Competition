#!/usr/bin/env bash
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval/bok_src
sed -i 's/\r$//' $B/*.sh
echo "== H3P provcheck"; bash $B/test_provcheck.sh 2>&1 | tail -11
echo "== H3L fresh"; bash $B/test_fresh.sh 2>&1 | tail -1
echo "== H3 regression"; bash $B/run_all_tests.sh 2>&1 | grep -E "ALL|SOME|FAIL"