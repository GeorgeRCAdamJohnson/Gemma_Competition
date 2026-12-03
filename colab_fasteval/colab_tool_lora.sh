#!/usr/bin/env bash
# Single visible terminal owns consent, budgeting, monitoring and runtime shutdown.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE="${1:?Pass the frozen prepared job folder}"
PACKAGE="$(cd -- "$PACKAGE" && pwd)"
COLAB="$HOME/colabw"
START=$SECONDS
CREATED=0
for file in registration.json bundle.tar stage.py status.py; do
    test -f "$PACKAGE/$file" || { echo "Missing $PACKAGE/$file" >&2; exit 2; }
done
SETTINGS="$(python3 - "$PACKAGE" <<'PY'
import hashlib,json,pathlib,re,sys
p=pathlib.Path(sys.argv[1]); r=json.loads((p/'registration.json').read_text())
assert re.fullmatch(r'e4b-tool-lora-20261117-p[0-9]+',r['session'])
assert re.fullmatch(r'/content/tool_lora_20261117_p[0-9]+',r['remote_root'])
assert r['session'].rsplit('-p',1)[1]==r['remote_root'].rsplit('_p',1)[1]
assert int(r['session'].rsplit('-p',1)[1])>=2
assert 900<=r['max_seconds']<=7200 and 0<r['max_cu']<=4.0
assert hashlib.sha256((p/'bundle.tar').read_bytes()).hexdigest()==r['bundle_sha256']
print(r['session'],r['max_seconds'],r['max_cu'],r['remote_root'])
PY
)"
read -r SESSION MAX_SECONDS MAX_CU REMOTE_ROOT <<< "$SETTINGS"
if [[ "${TOOL_LORA_BOUNDED:-0}" != 1 ]]; then
    exec timeout --foreground --signal=TERM --kill-after=60s "$((MAX_SECONDS - 60))s" \
        env TOOL_LORA_BOUNDED=1 bash "$0" "$@"
fi
test ! -e "$PACKAGE/launch_attempted" || { echo "This job already attempted launch; inspect, never relaunch." >&2; exit 2; }
retry_readonly() {
    local attempt output
    for attempt in 1 2 3; do
        (( SECONDS - START < MAX_SECONDS )) || { echo "Monitor deadline reached" >&2; return 1; }
        if output="$(timeout 65s "$@")"; then printf '%s\n' "$output"; return 0; fi
        printf '%s\n' "$output" >&2
        echo "Read-only request failed ($attempt/3)" >&2
        if (( attempt < 3 )); then sleep 5; fi
    done
    return 1
}
cleanup() {
    local result=$?
    if [[ "$CREATED" == 1 ]]; then
        timeout 40s "$COLAB" stop -s "$SESSION" || { echo "STOP FAILED: stop $SESSION manually NOW" >&2; exit 1; }
        timeout 15s "$COLAB" usage || { echo "Final usage receipt unavailable" >&2; exit 1; }
    fi
    exit "$result"
}
trap cleanup EXIT
trap 'exit 124' TERM INT
USAGE="$(retry_readonly "$COLAB" usage)"
printf '%s\n' "$USAGE" | tee "$PACKAGE/usage_before.txt"
STOP_BALANCE="$(printf '%s' "$USAGE" | python3 -c 'import re,sys; s=sys.stdin.read(); b=re.search(r"Current balance:\s*([0-9.]+)",s); a=re.search(r"Active assignments:\s*(\d+)",s); assert b and a,"Unknown usage format"; assert int(a[1])==0,"Existing allocation: inspect before launch"; assert float(b[1])>float(sys.argv[1]); print(round(float(b[1])-float(sys.argv[1]),2))' "$MAX_CU")"
check_budget() {
    local usage
    usage="$(retry_readonly "$COLAB" usage)"
    printf '%s\n' "$usage"
    printf '%s' "$usage" | python3 -c 'import re,sys; s=sys.stdin.read(); b=re.search(r"Current balance:\s*([0-9.]+)",s); r=re.search(r"Usage rate:\s*([0-9.]+)",s); a=re.search(r"Active assignments:\s*(\d+)",s); assert b and r and a,"Cannot parse budget"; assert float(b[1])>float(sys.argv[1]),"CU ceiling reached"; assert 0<float(r[1])<=2.0,"Unexpected billing rate"; assert int(a[1])==1,"Unexpected assignment count"' "$STOP_BALANCE"
}
echo "Authorized one L4; maximum${MAX_SECONDS}s or${MAX_CU}CU; stop balance $STOP_BALANCE CU. No automatic retry."
echo "Drive authorization stays in THIS visible terminal; grant access and press Enter here."
( set -o noclobber; printf 'attempted\n' > "$PACKAGE/launch_attempted" )
CREATED=1
"$COLAB" new -s "$SESSION" --gpu L4
check_budget | tee "$PACKAGE/usage_allocated.txt"
"$COLAB" exec -s "$SESSION" --timeout 30 --file "$HERE/_probe_mount.py"
"$COLAB" drivemount -s "$SESSION"
"$COLAB" upload -s "$SESSION" "$PACKAGE/bundle.tar" "/content/tool_lora_bundle.tar"
"$COLAB" exec -s "$SESSION" --timeout 45 --file "$PACKAGE/stage.py"
while (( SECONDS - START < MAX_SECONDS )); do
    STATUS="$(retry_readonly "$COLAB" exec -s "$SESSION" --timeout 45 --file "$PACKAGE/status.py")"
    printf '%s\n' "$STATUS" | tee "$PACKAGE/latest_status.txt"
    if grep -q '^LORA_TERMINAL_STATUS' <<< "$STATUS"; then
        retry_readonly "$COLAB" download -s "$SESSION" "$REMOTE_ROOT/results.tar" "$PACKAGE/results.tar"
        if grep -Eq '"state": "(engineering_complete|training_complete)"' <<< "$STATUS"; then
            echo "Build finished; result collected, serving not validated."
            exit 0
        fi
        echo "Remote build failed; receipts retained." >&2
        exit 1
    fi
    check_budget
    sleep 60
done
echo "Monitor deadline reached; shutting down this runtime." >&2
exit 1
