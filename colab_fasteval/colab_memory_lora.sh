#!/usr/bin/env bash
# User-visible launcher; Drive consent stays in this terminal.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TRAIN="$HERE/../train"
COLAB="$HOME/colabw"
SESSION="e4b-memory-lora-20261115-p1"
MAX_SECONDS=7200
STOP_BALANCE=271.09
CREATED=0
START=$SECONDS

for file in packed_memory_lora.py requirements_packed_memory.txt colab_packed_memory_job.py colab_packed_memory_status.py colab_packed_memory_stage.py; do
    test -f "$TRAIN/$file" || { echo "Missing $TRAIN/$file" >&2; exit 2; }
done
cleanup() {
    if [[ "$CREATED" == 1 ]]; then
        "$COLAB" stop -s "$SESSION" || { echo "STOP FAILED: manually stop $SESSION now" >&2; return 1; }
        "$COLAB" usage
    fi
}
trap cleanup EXIT
retry_readonly() {
    local attempt output
    for attempt in 1 2 3; do
        if (( SECONDS - START >= MAX_SECONDS )); then
            echo "Runtime deadline reached during monitoring." >&2
            return 1
        fi
        if output="$("$@")"; then
            printf '%s\n' "$output"
            return 0
        fi
        printf '%s\n' "$output" >&2
        echo "Read-only Colab check failed (attempt $attempt/3)." >&2
        if (( attempt < 3 )); then
            sleep 5
        fi
    done
    return 1
}
check_balance() {
    local usage balance
    usage="$(retry_readonly "$COLAB" usage)"
    printf '%s\n' "$usage"
    balance="$(printf '%s' "$usage" | python3 -c 'import re,sys; s=sys.stdin.read(); m=re.search(r"Current balance:\s*([0-9.]+)",s); assert m,"Cannot read CU balance"; print(m[1])')"
    python3 -c 'import sys; assert float(sys.argv[1])>float(sys.argv[2]),"CU stop balance reached"' "$balance" "$STOP_BALANCE"
}

echo "Registered synthetic memory-controller LoRA pilot; one L4; 2h maximum; stop at $STOP_BALANCE CU."
echo "This is not a leaderboard submission. Approve Drive in your browser and press Enter HERE."
check_balance
"$COLAB" new -s "$SESSION" --gpu L4
CREATED=1
"$COLAB" exec -s "$SESSION" --timeout 30 --file "$HERE/_probe_mount.py"
"$COLAB" drivemount -s "$SESSION"
"$COLAB" exec -s "$SESSION" --timeout 30 --file "$HERE/_probe_mount.py"
for file in packed_memory_lora.py requirements_packed_memory.txt colab_packed_memory_job.py colab_packed_memory_status.py; do
    "$COLAB" upload -s "$SESSION" "$TRAIN/$file" "/content/$file"
done
# The worker stages its source files before the restored environment is used.
"$COLAB" exec -s "$SESSION" --timeout 30 --file "$TRAIN/colab_packed_memory_stage.py"
while (( SECONDS - START < MAX_SECONDS )); do
    STATUS="$(retry_readonly "$COLAB" exec -s "$SESSION" --timeout 45 --file "$TRAIN/colab_packed_memory_status.py")"
    printf '%s\n' "$STATUS"
    if grep -q "LORA_TERMINAL_STATUS" <<< "$STATUS"; then
        echo "Remote job ended; stopping this Colab runtime."
        exit 0
    fi
    check_balance
    sleep 60
done
echo "Two-hour runtime cap reached; stopping this Colab runtime."
