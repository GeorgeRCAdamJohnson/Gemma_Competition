import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "colab_fasteval" / "colab_memory_lora.sh"

CLI = r"""#!/usr/bin/env bash
set -eu
count() {
    local file="$HOME/$1.count" n=0
    if [[ -f "$file" ]]; then read -r n < "$file"; fi
    n=$((n + 1))
    printf '%s\n' "$n" > "$file"
    printf '%s' "$n"
}
case "$1" in
    usage)
        n="$(count usage)"
        if [[ "$SCENARIO" == usage_retry && "$n" == 2 ]]; then
            echo "Temporary failure in name resolution" >&2
            exit 1
        fi
        printf 'Current balance: 277.09 compute units\nUsage rate: 1.94/hr\n'
        ;;
    exec)
        if [[ "${*: -1}" == *colab_packed_memory_status.py ]]; then
            n="$(count status)"
            if [[ "$SCENARIO" == persistent || ( "$SCENARIO" == status_retry && "$n" == 1 ) ]]; then
                echo "LORA_TERMINAL_STATUS untrusted partial response"
                echo "Temporary network failure" >&2
                exit 1
            fi
            if [[ "$n" == 1 ]]; then echo LORA_JOB_RUNNING
            else echo "LORA_TERMINAL_STATUS complete"
            fi
        fi
        ;;
    stop) count stop > /dev/null ;;
    new|drivemount|upload) ;;
    *) exit 2 ;;
esac
"""


@unittest.skipUnless(os.name == "posix", "Launcher integration requires Bash on Linux/WSL")
class MemoryLoraLauncherTests(unittest.TestCase):
    def run_launcher(self, scenario):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for name, content in (("colabw", CLI), ("sleep", "#!/usr/bin/env bash\nexit 0\n")):
                executable = home / name
                executable.write_text(content)
                executable.chmod(0o755)
            environment = dict(
                os.environ, HOME=str(home), PATH=str(home) + os.pathsep + os.environ["PATH"],
                SCENARIO=scenario,
            )
            result = subprocess.run(
                ["bash", str(LAUNCHER)], env=environment, capture_output=True, text=True, timeout=15,
            )
            counts = {path.stem: int(path.read_text()) for path in home.glob("*.count")}
            return result, counts

    def test_transient_usage_failure_does_not_stop_active_pilot(self):
        result, counts = self.run_launcher("usage_retry")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(counts["usage"], 4)
        self.assertEqual(counts["status"], 2)
        self.assertEqual(counts["stop"], 1)
        self.assertIn("attempt 1/3", result.stderr)

    def test_transient_status_failure_discards_partial_output(self):
        result, counts = self.run_launcher("status_retry")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(counts["status"], 2)
        self.assertEqual(counts["stop"], 1)
        self.assertNotIn("untrusted partial response", result.stdout)
        self.assertIn("untrusted partial response", result.stderr)

    def test_persistent_failure_still_stops_specific_runtime(self):
        result, counts = self.run_launcher("persistent")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(counts["status"], 3)
        self.assertEqual(counts["stop"], 1)
        self.assertNotIn("Remote job ended", result.stdout)


if __name__ == "__main__":
    unittest.main()
