#!/usr/bin/env bash
# Run every hybrid offline test against arms_hyb/H3_parallel.
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval/bok_src
sed -i 's/\r$//' "$B"/*.sh
echo "== in-branch check";  bash "$B/test_check.sh" | tail -8
echo "== edit + quorum + race"; bash "$B/run_hyb_tests.sh" 2>&1 | grep -E "FAIL|ALL|SOME"
echo "== escapes"; bash "$B/test_escapes.sh" | tail -1
echo "== A/B-round fixes"; bash "$B/test_ab_fixes.sh"
