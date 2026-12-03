#!/usr/bin/env bash
# Resume the bok-smoke2 chain on the already-created runtime whose Drive is mounted (the launcher that created it was
# killed). Same steps as _ab_chain.sh after the Drive mount: uploads, probe, preflight, guarded prep, keep-alive loop
# that stops the runtime when the driver is done. Foreground; log /tmp/bok_smoke2_resume.log
set -uo pipefail
S=bok-smoke2
R=/mnt/c/Users/biges/Gemma/Gemma_Competition/colab_fasteval
C="$HOME/colabw"
LAUNCH=$(mktemp /tmp/colab-launch.XXXXXX)
cat > "$LAUNCH" <<'EOF'
{"arms": "arms", "out": "/content/ab", "tag": "e4b_bok_smoke2_20261128", "rounds": 1, "round_from": 1,
 "deadline_h": 3.0, "gpu_utilization": 0.85, "model_name": "gemma-4-e4b-it-qat-w4a16-ct", "model_archive": "", "conc": 4}
EOF
"$C" upload -s "$S" "$R/_bok_smoke_inputs.tar" /content/ab_inputs.tar &&
"$C" upload -s "$S" "$LAUNCH" /content/launch.json &&
for f in _gpu_prep_ab.py:gpu_prep_ab.py _launch_if_ready.py:launch_if_ready.py _keepalive_auto.py:_keepalive_auto.py \
         _prep_guarded.py:_prep_guarded.py _probe_mount.py:_probe_mount.py _preflight_output_tag.py:_preflight_output_tag.py \
         _verify_model_dir.py:_verify_model_dir.py; do
  "$C" upload -s "$S" "$R/${f%%:*}" "/content/${f##*:}" || { echo "RESUME: upload failed $f"; exit 1; }
done
"$C" exec -s "$S" -f "$R/_probe_mount.py"
"$C" exec -s "$S" -f "$R/_preflight_output_tag.py" || { echo "RESUME: preflight failed"; exit 2; }
"$C" exec -s "$S" -f "$R/_prep_guarded.py" || { echo "RESUME: prep failed"; exit 2; }
echo "RESUME: prep started; keep-alive loop"
: > "/tmp/keepalive_$S.log"
for n in $(seq 1 200); do
  "$C" exec -s "$S" -f "$R/_keepalive_auto.py" --timeout 43200 2>&1 | tee -a "/tmp/keepalive_$S.log"
  if grep -q "stop:" "/tmp/keepalive_$S.log"; then
    echo "RESUME: keep-alive finished; stopping runtime."
    "$C" stop -s "$S"
    exit 0
  fi
  sleep 15
done
