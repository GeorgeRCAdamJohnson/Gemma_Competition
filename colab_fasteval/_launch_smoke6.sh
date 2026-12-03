#!/usr/bin/env bash
# Foreground launcher for smoke 6: 8 coin-flip tasks, arms C_v11 + H3_parallel (hybrid, quorum stop, fuzzy edits),
# ONE task at a time (AB_CONC=1) to measure the scorer-like time ratio. Input fifo /tmp/smoke6.in, log /tmp/smoke6.log.
cd /mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
sed -i 's/\r$//' colab_startup_template.sh _ab_chain.sh 2>/dev/null
export SESSION_NAME=hyb-smoke6 RUN_TAG=e4b_hyb_smoke6_flip_c1_20261129 INPUT_BUNDLE="$PWD/_flip_smoke_inputs.tar" \
       ROUNDS=1 ROUND_FROM=1 DEADLINE_H=3 AB_CONC=1 ARMS_DIR=arms
rm -f /tmp/smoke6.in; mkfifo /tmp/smoke6.in
( exec 3>/tmp/smoke6.in; echo "$SESSION_NAME" >&3; sleep 86400 ) &
bash colab_startup_template.sh < /tmp/smoke6.in 2>&1 | tee /tmp/smoke6.log
