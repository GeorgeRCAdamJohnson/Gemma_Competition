# Runs ON the GPU VM: layout of the running H3 pass output (to find traces/patches mid-pass).
import os, subprocess
print(subprocess.run("ls /content/ab/H3_parallel/; ls /content/ab/H3_parallel/round_1 | head; "
                     "find /content/ab/H3_parallel -name '*14463*' | head; find / -name 'trace_fastapi_14463*' 2>/dev/null | head",
                     shell=True, capture_output=True, text=True).stdout)
