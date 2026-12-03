#!/usr/bin/env bash
# Foreground launcher for the best-of-k smoke run (keep this process alive; it runs the whole chain).
# Input comes from /tmp/bok_smoke.in (a fifo): the session name is written first; later Enter presses for the Drive
# prompt are written with:  echo > /tmp/bok_smoke.in
# Log: /tmp/bok_smoke.log
cd /mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
sed -i 's/\r$//' colab_startup_template.sh _ab_chain.sh 2>/dev/null
export SESSION_NAME=hyb-smoke5 RUN_TAG=e4b_hyb_smoke5_20261129 INPUT_BUNDLE="$PWD/_hyb_smoke_inputs.tar" ROUNDS=1 \
       ROUND_FROM=1 DEADLINE_H=3 AB_CONC=4 ARMS_DIR=arms
rm -f /tmp/bok_smoke.in; mkfifo /tmp/bok_smoke.in
( exec 3>/tmp/bok_smoke.in; echo "$SESSION_NAME" >&3; sleep 86400 ) &
bash colab_startup_template.sh < /tmp/bok_smoke.in 2>&1 | tee /tmp/bok_smoke.log
