#!/usr/bin/env bash
# Foreground launcher for the H3 39-task A/B, VM a (rounds 1-4); per-arm concurrency from arm_conc.json: 8 coin-flip tasks, arms C_v11 + H3_parallel (hybrid, quorum stop, fuzzy edits),
# ONE task at a time (AB_CONC=1) to measure the scorer-like time ratio. Input fifo /tmp/ab_c.in, log /tmp/ab_c.log.
cd /mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
sed -i 's/\r$//' colab_startup_template.sh _ab_chain.sh 2>/dev/null
export SESSION_NAME=hyb3-ab-c RUN_TAG=e4b_hyb3_ab2_c_20261130 INPUT_BUNDLE="$PWD/_hyb3_ab_inputs.tar" \
       ROUNDS=4 ROUND_FROM=1 DEADLINE_H=3.5 AB_CONC=4 ARMS_DIR=arms
rm -f /tmp/ab_c.in; mkfifo /tmp/ab_c.in
( exec 3>/tmp/ab_c.in; echo "$SESSION_NAME" >&3; sleep 86400 ) &
bash colab_startup_template.sh < /tmp/ab_c.in 2>&1 | tee /tmp/ab_c.log
