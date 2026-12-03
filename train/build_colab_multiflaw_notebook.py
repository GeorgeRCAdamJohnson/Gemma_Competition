"""Build train/colab_e4b_multiflaw_lora.ipynb (spec: train/MULTIFLAW_LORA_SPEC.md).

Run all cells on a Colab L4 runtime. Training runs as a background process that writes to Drive, so the monitor cell
can be interrupted or the browser closed without stopping it.
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = ("multiflaw_lora_trainer_v1.py", "chunked_repair_loss_v1.py", "packed_memory_lora.py",
         "packed_lora_checks.py", "tool_state_data.py")

INTRO = """# Multi-flaw E4B LoRA v1 (Colab L4)

Spec: `train/MULTIFLAW_LORA_SPEC.md`. Trains on the 81 real repair records (70 train / 10 validation by repository,
`babel-1132` excluded), r16 / alpha 8 on q/k/v/o/gate/up/down, lr 2e-5, accumulation 4, 2 epochs (36 updates).

1. Runtime > Change runtime type > **L4**. Then Run all.
2. The setup cell mounts Drive, unpacks the cached environment and copies the model (~10 min).
3. The launch cell starts training in the background (~40-50 min). The monitor cell prints progress; interrupting it
   does not stop training.
4. Outputs: `MyDrive/gemma_fasteval/lora_runs/<RUN_TAG>/` (`status.json`, `curve.jsonl`, `val.jsonl`,
   `checkpoints/`, final `adapter/`, `report.json`, `train.log`).
5. After a disconnect: reconnect, set `RESUME = True`, Run all. It continues from the latest checkpoint.
6. Delete the runtime when `MF_DONE` appears.
"""

SETTINGS = '''RUN_TAG = "e4b-multiflaw-v1b-20261125"
RESUME = False

DRIVE = "/content/drive/MyDrive"
DATA_DIR = DRIVE + "/gemma_fasteval/training_data/multiflaw_v1"
BASE_MODEL_DRIVE = DRIVE + "/gemma-4-developer-agent-cache/models/google/gemma-4/Other/gemma-4-e4b-it-qat-w4a16-ct/2"
ENV_TAR = DRIVE + "/gemma_fasteval/colab_env/colab_env.tar"
OUTPUT_ROOT = DRIVE + "/gemma_fasteval/lora_runs"

TRAIN_ARGS = {
    "rank": 16, "alpha": 8, "dropout": 0.0,   # 0 saves activation memory on L4
    "targets": "q_proj,k_proj,v_proj,o_proj,gate_proj,up_proj,down_proj",
    "lr": 2e-5, "warmup": 0.05, "lr-floor": 0.1, "weight-decay": 0.01,
    "epochs": 2, "accumulate": 4, "seed": 42,
    "max-length": 12100,          # rows longer than this are skipped (all 81 are <= 12,025)
    "checkpoint-every": 6,
    "max-runtime-seconds": 3 * 3600,
}
'''

SETUP = '''import hashlib, json, os, subprocess, sys, time
from pathlib import Path

if {n: hashlib.sha256(t.encode("utf-8")).hexdigest() for n, t in SOURCES.items()} != SOURCE_SHA256:
    raise ValueError("Embedded sources differ from their build hashes")

def sh(cmd):
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)

if not Path(DRIVE).is_dir():
    from google.colab import drive
    drive.mount("/content/drive")

gpus = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], text=True).strip()
print("GPU:", gpus)
if len(gpus.splitlines()) != 1:
    raise RuntimeError("Use a runtime with exactly one GPU")

for name in ("data.jsonl", "encoding.json"):
    if not (Path(DATA_DIR) / name).is_file():
        raise FileNotFoundError(f"Missing {DATA_DIR}/{name}")

t = time.time()
PY = "/content/venv/bin/python"
if not Path(PY).is_file():
    sh(f"tar -xf '{ENV_TAR}' -C /")
print("env ready", round(time.time() - t), "s")
# The cached environment has no peft (the length probe installed it too); pin it without touching torch/transformers.
if subprocess.run([PY, "-c", "import peft"], capture_output=True).returncode != 0:
    sh(f"{PY} -m pip install -q --no-deps peft==0.21.3")
print(subprocess.check_output([PY, "-c", "import torch,transformers,peft;print(torch.__version__,transformers.__version__,peft.__version__,torch.cuda.is_available())"], text=True))

MODEL = "/content/e4b_model"
weight = Path(MODEL) / "model.safetensors"
if not (weight.is_file() and weight.stat().st_size == 11513861828):
    sh(f"rm -rf {MODEL} && cp -a '{BASE_MODEL_DRIVE}' {MODEL}")
if Path(MODEL, "model.safetensors").stat().st_size != 11513861828:
    raise ValueError("E4B model.safetensors size mismatch")
print("model ready", round(time.time() - t), "s")

CODE = Path("/content/multiflaw_code")
CODE.mkdir(exist_ok=True)
for name, text in SOURCES.items():
    (CODE / name).write_text(text, encoding="utf-8")
print("SETUP_OK")
'''

LAUNCH = '''OUT = Path(OUTPUT_ROOT) / RUN_TAG
if OUT.exists() and not RESUME:
    raise FileExistsError(f"{OUT} exists: set RESUME = True to continue it, or change RUN_TAG")
cmd = [PY, "-u", str(CODE / "multiflaw_lora_trainer_v1.py"),
       "--base", MODEL, "--data", f"{DATA_DIR}/data.jsonl", "--encoding", f"{DATA_DIR}/encoding.json",
       "--out", str(OUT)]
for key, value in TRAIN_ARGS.items():
    cmd += [f"--{key}", str(value)]
if RESUME:
    cmd.append("--resume")
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / "train.log"
env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUNBUFFERED="1",
           TOKENIZERS_PARALLELISM="false", PYTHONNOUSERSITE="1",
           PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
log_handle = open(LOG, "a", encoding="utf-8")
log_handle.write("\\n=== launch " + time.strftime("%Y-%m-%d %H:%M:%S") + " " + " ".join(cmd) + "\\n")
log_handle.flush()
PROC = subprocess.Popen(cmd, cwd=str(CODE), env=env, stdout=log_handle, stderr=subprocess.STDOUT,
                        start_new_session=True)
print("TRAINING_STARTED pid", PROC.pid, "log", LOG)
'''

MONITOR = '''# Prints new log lines until training ends. Interrupting this cell does NOT stop training.
pos = 0
try:
    while True:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            f.seek(pos)
            chunk = f.read()
            pos = f.tell()
        for line in chunk.splitlines():
            if "Warning" in line or "warnings.warn" in line:
                continue
            print(line[:400], flush=True)
        code = PROC.poll()
        if code is not None:
            print("TRAINING_EXIT_CODE", code)
            break
        time.sleep(20)
except KeyboardInterrupt:
    print("Monitor stopped; training continues in the background (pid", PROC.pid, ")")
'''

SUMMARY = '''status = OUT / "status.json"
print(status.read_text() if status.exists() else "no status.json yet")
for name in ("val.jsonl",):
    p = OUT / name
    if p.exists():
        print(name, p.read_text())
print("checkpoints:", sorted(x.name for x in (OUT / "checkpoints").glob("step_*")) if (OUT / "checkpoints").exists() else [])
report = OUT / "report.json"
if report.exists():
    r = json.loads(report.read_text())
    print(json.dumps({k: r[k] for k in ("gpu", "targets", "trainable_params", "updates_planned", "completed_updates",
                                        "skipped_windows", "validation", "adapter", "peak_gib")}, indent=2))
    print("Final adapter:", OUT / "adapter", "-- delete the Colab runtime now.")
'''


def cell(kind, cell_id, source):
    result = {"cell_type": kind, "id": cell_id, "metadata": {}, "source": source.splitlines(keepends=True)}
    if kind == "code":
        result.update(execution_count=None, outputs=[])
    return result


def build():
    sources = {name: (ROOT / name).read_text(encoding="utf-8") for name in FILES}
    hashes = {name: hashlib.sha256(text.encode("utf-8")).hexdigest() for name, text in sources.items()}
    payload = "SOURCES = {\n" + "".join(f"    {n!r}: {s!r},\n" for n, s in sources.items()) + \
        "}\nSOURCE_SHA256 = " + repr(hashes) + "\nprint('sources loaded:', list(SOURCES))\n"
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                     "language_info": {"name": "python"}, "accelerator": "GPU",
                     "colab": {"gpuType": "L4", "provenance": []}},
        "cells": [cell("markdown", "intro", INTRO), cell("code", "settings", SETTINGS),
                  cell("code", "sources", payload), cell("code", "setup", SETUP),
                  cell("code", "launch", LAUNCH), cell("code", "monitor", MONITOR),
                  cell("code", "summary", SUMMARY)],
    }


def main():
    out = ROOT / "colab_e4b_multiflaw_lora.ipynb"
    data = (json.dumps(build(), indent=1) + "\n").encode("utf-8")
    out.write_bytes(data)
    print("Created", out, hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
