#!/usr/bin/env bash
# Hold a client connection to session $1 for the whole run: re-attach _keepalive_auto.py whenever the CLI stream drops
# (Colab reclaims a VM a few minutes after its last client connection). When the keep-alive prints "stop:", stop the
# session. Log /tmp/keeploop_$1.log
S="$1"; R=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval; C="$HOME/colabw"
L="/tmp/keeploop_$S.log"; : > "$L"
for n in $(seq 1 300); do
  "$C" exec -s "$S" -f "$R/_keepalive_auto.py" --timeout 43200 >> "$L" 2>&1
  if grep -q "stop:" "$L"; then
    echo "$(date -u +%H:%M:%S) keep-alive finished; stopping $S" >> "$L"
    "$C" stop -s "$S" >> "$L" 2>&1
    exit 0
  fi
  echo "$(date -u +%H:%M:%S) stream ended; reattach $n" >> "$L"
  sleep 15
done
