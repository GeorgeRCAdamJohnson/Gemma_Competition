"""Disposable L4 probe of the checkpointed target-chunk loss."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import time

if __package__:
    from . import chunked_repair_loss_v1, packed_memory_lora
    from .colab_evidence_to_edit_pilot import (
        MAX_CU, PACKAGES, physical_l4, save, stage_environment_and_base, visible,
    )
    from .colab_repair_length_probe import FULL_TOKENS, PREFIX_TOKENS, WALL_SECONDS
    from .colab_repair_length_probe import check_inputs as check_v2_inputs
else:
    import chunked_repair_loss_v1
    import packed_memory_lora
    from colab_evidence_to_edit_pilot import (
        MAX_CU, PACKAGES, physical_l4, save, stage_environment_and_base, visible,
    )
    from colab_repair_length_probe import FULL_TOKENS, PREFIX_TOKENS, WALL_SECONDS
    from colab_repair_length_probe import check_inputs as check_v2_inputs


TAG = "e4b-repair-length-probe-v3"


def check_inputs(rate, balance, approval):
    if approval != "run chunked length probe":
        raise ValueError('Set APPROVAL = "run chunked length probe"')
    check_v2_inputs(rate, balance, "run length probe")


def child(base, output):
    import torch
    from peft import LoraConfig, get_peft_model

    if torch.cuda.device_count() != 1 or "L4" not in torch.cuda.get_device_name(0):
        raise RuntimeError("The probe requires exactly one NVIDIA L4")
    torch.manual_seed(42)
    torch.cuda.reset_peak_memory_stats()
    model, _ = packed_memory_lora.load_text_model(base)
    if (model.config.num_hidden_layers, model.config.num_kv_shared_layers) != (42, 18):
        raise ValueError("Unexpected E4B text architecture")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    targets = packed_memory_lora.lora_target_modules(model)
    adapter = get_peft_model(model, LoraConfig(
        r=8, lora_alpha=4, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
        target_modules=targets,
    ))
    parameters = [parameter for parameter in adapter.parameters() if parameter.requires_grad]
    if len(parameters) != 132:
        raise ValueError("Unexpected q/v adapter tensor count")
    adapter.train()
    row = {"id": "synthetic-length-probe", "input_ids": [1] * FULL_TOKENS,
           "prefix": PREFIX_TOKENS, "split": "train"}
    start = time.monotonic()
    loss = packed_memory_lora.backward_window(
        [row], FULL_TOKENS - PREFIX_TOKENS,
        lambda value: chunked_repair_loss_v1.loss_sum(model, value),
    )
    grads = [parameter.grad for parameter in parameters]
    if (not all(grad is not None and torch.isfinite(grad).all() for grad in grads)
            or not any(torch.count_nonzero(grad) for grad in grads)):
        raise RuntimeError("Missing, nonfinite or all-zero adapter gradients")
    torch.cuda.synchronize()
    result = {
        "status": "synthetic_forward_backward_passed", "full_tokens": FULL_TOKENS,
        "prefix_tokens": PREFIX_TOKENS, "target_tokens": FULL_TOKENS - PREFIX_TOKENS,
        "loss_version": chunked_repair_loss_v1.LOSS_VERSION,
        "chunk_tokens": chunked_repair_loss_v1.CHUNK_TOKENS,
        "loss_per_target_token": loss, "forward_backward_seconds": time.monotonic() - start,
        "peak_cuda_bytes": torch.cuda.max_memory_allocated(), "optimizer_updates": 0,
        "training_ready": False, "serving_validated": False,
    }
    save(output / "probe_result.json", result)
    print("LENGTH_PROBE_OK", result, flush=True)


def run(root, drive, rate, balance, approval, install, started):
    check_inputs(rate, balance, approval)
    deadline = started + WALL_SECONDS
    if time.monotonic() >= deadline:
        raise TimeoutError("Probe budget expired before launch")
    device = physical_l4()
    output = drive / "gemma_fasteval" / "lora_runs" / TAG
    output.mkdir(exist_ok=False)
    save(output / "runtime.json", {
        "device": device, "reported_cu_per_hour": rate, "reported_available_cu": balance,
        "wall_cap_seconds": WALL_SECONDS, "job_cu_ceiling": MAX_CU,
        "full_tokens": FULL_TOKENS, "prefix_tokens": PREFIX_TOKENS,
        "loss_version": chunked_repair_loss_v1.LOSS_VERSION,
        "chunk_tokens": chunked_repair_loss_v1.CHUNK_TOKENS,
        "optimizer_updates": 0, "packages": PACKAGES,
    })
    outcome = {"status": "failed", "optimizer_updates": 0, "training_ready": False}
    try:
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false", PYTHONNOUSERSITE="1",
                   CUDA_VISIBLE_DEVICES=str(device["index"]), PIP_CONFIG_FILE=os.devnull)
        with (output / "run.log").open("x", encoding="utf-8") as log:
            python, model = stage_environment_and_base(
                root, output, drive, deadline, env, log, allow_dependency_install=install)
            visible([str(python), "-u", str(root / "colab_repair_length_probe_v3.py"),
                     "child", "--base", str(model), "--output", str(output)], deadline, env, log)
        result = json.loads((output / "probe_result.json").read_text(encoding="utf-8"))
        if (result["status"] != "synthetic_forward_backward_passed"
                or result["full_tokens"] != FULL_TOKENS or result["prefix_tokens"] != PREFIX_TOKENS
                or result["target_tokens"] != FULL_TOKENS - PREFIX_TOKENS
                or result["loss_version"] != chunked_repair_loss_v1.LOSS_VERSION
                or result["chunk_tokens"] != chunked_repair_loss_v1.CHUNK_TOKENS
                or result["optimizer_updates"] != 0):
            raise ValueError("Probe result does not match the registered synthetic geometry and loss")
        outcome["status"] = result["status"]
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError) as error:
        outcome["failure_type"] = type(error).__name__
        raise
    finally:
        outcome["elapsed_seconds"] = time.monotonic() - started
        outcome["estimated_cu_at_entered_rate"] = outcome["elapsed_seconds"] * rate / 3600
        save(output / "outcome.json", outcome)
        print("LENGTH_PROBE_END", outcome["status"], str(output), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("child",))
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    child(args.base, args.output)
