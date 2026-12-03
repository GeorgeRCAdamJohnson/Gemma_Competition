#!/usr/bin/env bash
# Local status of both A/B launchers (VM a and b): last meaningful lines of each launcher log.
for n in a b; do
  echo "== VM $n"
  grep -vE 'new version|colab update|silence|│|╭|╰' "/tmp/ab_$n.log" 2>/dev/null \
    | grep -E 'Mounted|drive mounted|CHAIN|keep:|stop|Press Enter|Authoriz|Run chain' | tail -3 | cut -c1-120
done
