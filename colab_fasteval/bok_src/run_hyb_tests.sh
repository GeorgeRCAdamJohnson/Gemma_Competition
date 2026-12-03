#!/usr/bin/env bash
# Run the hybrid edit/quorum tests and the race test against arms_hyb/H3_parallel.
B=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
cd /mnt/c/Users/biges/Gemma/Gemma_Competition
[ -x /tmp/bokvenv/bin/python ] || { python3 -m venv --without-pip /tmp/bokvenv && /tmp/bokvenv/bin/python colab_fasteval/bok_src/install_wheels.py Outputs/_wheels_pytest > /dev/null; }
sed -i 's/\r$//' "$B/bok_src/test_hyb.sh" "$B/bok_src/test_race.sh"
export SKA="$B/arms_hyb/H3_parallel/skills"
bash "$B/bok_src/test_hyb.sh"
echo "== race"
bash "$B/bok_src/test_race.sh" | tail -1
