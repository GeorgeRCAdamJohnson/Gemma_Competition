# Runs ON the GPU VM: copy every finished H3 task's harness log, trace and patch, the pass stderr, and task_results to
# Drive (H3_parallel_live), before the VM is stopped.
import glob, os, shutil
tag = open("/content/launch.json").read().split('"tag": "')[1].split('"')[0]
n = 0
for f in (glob.glob("/content/ab/H3_parallel/round_*/logs/*.log") + glob.glob("/content/ab/H3_parallel/round_*/traces/*.json")
          + glob.glob("/content/ab/H3_parallel/round_*/patches/*.patch") + glob.glob("/content/ab/H3_parallel/round_*/*.txt")
          + glob.glob("/content/ab/H3_parallel/round_*/task_results.jsonl")):
    rel = f.split("/content/ab/H3_parallel/")[1]
    dst = f"/content/drive/MyDrive/gemma_fasteval/ab_runs/{tag}/H3_parallel_live/{rel}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy(f, dst); n += 1
print("copied", n, flush=True)
