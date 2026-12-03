# Runs ON the GPU VM: copy the finished H3 traces/patches of the running passes to Drive (small, quick), so they can be
# read locally while the pass is still running.
import glob, os, shutil
n = 0
for f in glob.glob("/content/ab/H3_parallel/round_*/traces/trace_*.json") + glob.glob("/content/ab/H3_parallel/round_*/patches/*.patch"):
    parts = f.split("/")
    rnd, kind, name = parts[4], parts[5], parts[6]
    tag = open("/content/launch.json").read().split('"tag": "')[1].split('"')[0]
    dst = f"/content/drive/MyDrive/gemma_fasteval/ab_runs/{tag}/H3_parallel_live/{rnd}/{kind}/{name}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy(f, dst)
    n += 1
print("copied", n, flush=True)
