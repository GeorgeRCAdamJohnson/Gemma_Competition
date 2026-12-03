# Runs ON the GPU VM: driver log tail, vLLM server log tail, GPU memory, processes.
import glob, subprocess, time
from pathlib import Path
print("now", time.strftime("%H:%M:%S"))
p = Path("/content/ab.log")
print("--- ab.log\n" + ("\n".join(p.read_text(errors="replace").splitlines()[-8:]) if p.exists() else "(none)"))
logs = sorted(glob.glob("/tmp/*vllm*.log") + glob.glob("/content/**/vllm*.log", recursive=True) + glob.glob("/tmp/adk*/*.log"),
              key=lambda f: Path(f).stat().st_mtime)
for f in logs[-2:]:
    print(f"--- {f}\n" + "\n".join(Path(f).read_text(errors="replace").splitlines()[-15:]))
print(subprocess.run("nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; "
                     "ps aux | grep -E 'vllm|gpu_ab_run' | grep -v grep | awk '{print $2, $10, $11, $12, $13}' | head -5",
                     shell=True, capture_output=True, text=True).stdout)
