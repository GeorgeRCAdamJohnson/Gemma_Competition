#!/usr/bin/env bash
# Run test_tools.sh against the built K3 and K5 arms.
export PATH=/tmp/bokvenv/bin:/usr/bin:/bin
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
sed -i 's/\r$//' "$B/bok_src/test_tools.sh"
for k in K3 K5; do
  echo "=== $k"
  SKD="$B/arms_bok/${k}_parallel/skills/bok-c1/scripts" SKB="$B/arms_bok/${k}_parallel/skills/bok/scripts" \
    bash "$B/bok_src/test_tools.sh"
done
