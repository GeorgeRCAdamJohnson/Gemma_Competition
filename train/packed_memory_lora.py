"""Small synthetic memory-controller pilot using the locally cached packed E4B base.

The packed-to-BF16 approach was identified in Dmitrii Gluzdov's public E4B
training recipe. This implementation trains only text q/v adapters and does
not download weights or establish compatibility with the serving engine.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import time


TOOLS = [{
    "type": "function", "function": {
        "name": "run_skill_script", "description": "Run a sandbox skill script.",
        "parameters": {
            "type": "object", "properties": {
                "skill_name": {"type": "string"}, "file_path": {"type": "string"},
                "args": {"type": "object"},
            }, "required": ["skill_name", "file_path"],
        },
    },
}]


def examples():
    rows = []
    for index in range(12):
        for action in ("recall", "show"):
            instruction = (
                "Start this fresh fixer invocation by recalling task-memory, before other tools."
                if action == "recall" else
                "Recall has completed. Candidate 1 was rolled back and its preview is truncated. "
                "Inspect its saved patch before deciding whether it applies. Do not assume it is applied."
            )
            arguments: dict[str, str | int] = {"action": action}
            if action == "show":
                arguments.update(candidate=1, offset=0)
            rows.append({
                "id": f"synthetic-{action}-{index}",
                "split": "validation" if index >= 10 else "train",
                "messages": [
                    {"role": "user", "content": (
                        f"Synthetic practice task {index}: repair a boundary check in module_{index}.py. "
                        + instruction
                    )},
                    {"role": "assistant", "tool_calls": [{
                        "type": "function", "function": {
                            "name": "run_skill_script", "arguments": {
                                "skill_name": "task-memory", "file_path": "scripts/memory.py",
                                "args": arguments,
                            },
                        },
                    }]},
                ],
            })
    return rows


def encode(tokenizer, row, cap, *, enable_thinking=None):
    messages = row["messages"]
    tools = row.get("tools", TOOLS)
    thinking = {} if enable_thinking is None else {"enable_thinking": enable_thinking}
    prefix = tokenizer.apply_chat_template(
        messages[:-1], tools=tools, tokenize=True, return_dict=False, add_generation_prompt=True,
        **thinking,
    )
    full = tokenizer.apply_chat_template(
        messages, tools=tools, tokenize=True, return_dict=False, add_generation_prompt=False,
        **thinking,
    )
    if full[:len(prefix)] != prefix or not 0 < len(prefix) < len(full) <= cap:
        raise ValueError(f"Unstable or oversized native template: {row['id']}")
    return {"input_ids": full, "prefix": len(prefix), "id": row["id"], "split": row["split"]}


def encode_training_rows(tokenizer, rows, cap, receipt):
    thinking = receipt.get("enable_thinking")
    if thinking is not None and type(thinking) is not bool:
        raise ValueError("Invalid thinking setting in data receipt")
    return [encode(tokenizer, row, cap, enable_thinking=thinking) for row in rows]


def load_rows(dataset, engineering_pilot=False, exploratory_data=False):
    if engineering_pilot and exploratory_data:
        raise ValueError("Choose either the engineering pilot or exploratory-data mode")
    if dataset is None:
        if exploratory_data:
            raise ValueError("Exploratory-data mode requires an explicit dataset")
        return examples(), {"kind": "original p1 protocol pilot"}
    if __package__:
        from .tool_state_data import validate_rows
    else:
        from tool_state_data import validate_rows
    raw = dataset.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    counts = validate_rows(rows)
    manifest_path = dataset.parent / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if hashlib.sha256(raw).hexdigest() != manifest["dataset_sha256"]:
        raise ValueError("Dataset differs from manifest")
    if manifest.get("training_ready") is not True and not (engineering_pilot or exploratory_data):
        raise ValueError("Dataset is not training-ready; explicitly select engineering-pilot or exploratory-data")
    return rows, {"kind": "external tool-state data", "dataset_sha256": manifest["dataset_sha256"],
                  "split_counts": counts, "engineering_pilot": engineering_pilot,
                  "exploratory_data": exploratory_data,
                  "manifest": manifest}


def training_windows(rows, steps, accumulate):
    if steps <= 0 or accumulate <= 0:
        raise ValueError("Steps and accumulation must be positive")
    windows = [rows[start:start + accumulate] for start in range(0, len(rows), accumulate)]
    if steps > len(windows):
        raise ValueError(f"Requested {steps} updates but one pass permits only {len(windows)}")
    for window in windows[:steps]:
        tokens = sum(len(row["input_ids"]) - row["prefix"] for row in window)
        if tokens <= 0:
            raise ValueError("No supervised tokens in accumulation window")
        yield window, tokens


def backward_window(window, tokens, loss_sum):
    import torch

    observed_loss = 0.0
    for row in window:
        value = loss_sum(row) / tokens
        if not torch.isfinite(value):
            raise RuntimeError("Nonfinite training loss")
        observed_loss += float(value.detach())
        value.backward()
    return observed_loss


def save_training_checkpoint(model, directory, step):
    checkpoint = directory / f"step_{step:06d}"
    checkpoint.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(checkpoint, safe_serialization=True)
    adapter = checkpoint / "adapter_model.safetensors"
    receipt = {"step": step, "adapter_sha256": hashlib.sha256(adapter.read_bytes()).hexdigest(),
               "format": "native PEFT checkpoint", "serving_validated": False}
    (checkpoint / "checkpoint_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print("LORA_CHECKPOINT", receipt, flush=True)


def source_name(name):
    if not name.startswith("model."):
        raise ValueError(f"Unexpected text parameter: {name}")
    return "model.language_model." + name[len("model."):]


def lora_target_modules(model):
    layers = model.config.num_hidden_layers
    shared_kv = getattr(model.config, "num_kv_shared_layers", 0)
    if not 0 <= shared_kv < layers:
        raise ValueError(f"Invalid shared-KV layer count: {shared_kv}/{layers}")
    targets = [
        name for name, _ in model.named_modules()
        if name.startswith("model.layers.")
        and name.endswith((".self_attn.q_proj", ".self_attn.v_proj"))
    ]
    q_targets = [name for name in targets if name.endswith(".self_attn.q_proj")]
    v_targets = [name for name in targets if name.endswith(".self_attn.v_proj")]
    expected = {"q_proj": layers, "v_proj": layers - shared_kv}
    actual = {"q_proj": len(q_targets), "v_proj": len(v_targets)}
    if actual != expected:
        raise ValueError(f"Unexpected LoRA target coverage: expected={expected}, actual={actual}")
    return targets


def load_text_model(directory):
    import torch
    from accelerate import init_empty_weights
    from compressed_tensors.compressors.pack_quantized import PackedQuantizationCompressor
    from compressed_tensors.quantization import QuantizationScheme
    from safetensors import safe_open
    from transformers import Gemma4ForCausalLM, Gemma4TextConfig

    raw = json.loads((directory / "config.json").read_text())
    if raw["model_type"] != "gemma4" or not raw["text_config"].get("tie_word_embeddings"):
        raise ValueError("Expected tied-embedding Gemma-4 text configuration")
    groups = list(raw["quantization_config"]["config_groups"].values())
    if len(groups) != 1:
        raise ValueError("Only a single packed quantization scheme is supported")
    scheme = QuantizationScheme(**groups[0])
    config = Gemma4TextConfig(**raw["text_config"])
    config._attn_implementation = "sdpa"
    config.use_cache = False
    with init_empty_weights():
        model = Gemma4ForCausalLM(config)
    loaded_buffers = []
    with safe_open(directory / "model.safetensors", framework="pt", device="cpu") as weights:
        keys = set(weights.keys())
        for name, parameter in list(model.named_parameters()):
            if name == "lm_head.weight":
                continue
            source = source_name(name)
            if source in keys:
                tensor = weights.get_tensor(source)
            else:
                stem = source.removesuffix(".weight") + "."
                packed = {key[len(stem):]: weights.get_tensor(key) for key in keys if key.startswith(stem)}
                if "weight_packed" not in packed:
                    raise ValueError(f"Missing checkpoint parameter: {source}")
                tensor = PackedQuantizationCompressor.decompress(packed, scheme)["weight"]
            if tensor.shape != parameter.shape or tensor.dtype != torch.bfloat16:
                raise ValueError(f"Checkpoint shape/dtype mismatch: {source}")
            parent, attribute = name.rsplit(".", 1)
            setattr(model.get_submodule(parent), attribute,
                    torch.nn.Parameter(tensor.to("cuda"), requires_grad=False))
        model.lm_head.weight = model.model.embed_tokens.weight
        for name, buffer in list(model.named_buffers()):
            parent, attribute = name.rsplit(".", 1)
            source = source_name(name)
            if source in keys:
                value = weights.get_tensor(source)
                if value.shape != buffer.shape:
                    raise ValueError(f"Checkpoint buffer shape mismatch: {source}")
                loaded_buffers.append(name)
            elif attribute in model.get_submodule(parent)._non_persistent_buffers_set and not buffer.is_meta:
                value = buffer
            else:
                raise ValueError(f"Missing persistent checkpoint buffer: {source}")
            setattr(model.get_submodule(parent), attribute, value.to("cuda"))
    if len(loaded_buffers) != raw["text_config"]["num_hidden_layers"]:
        raise ValueError(f"Unexpected persistent buffer coverage: {loaded_buffers}")
    if any(parameter.is_meta for parameter in model.parameters()):
        raise ValueError("Uninitialized model parameters")
    model.requires_grad_(False)
    return model, {"persistent_buffers": loaded_buffers, "tied_embeddings": True}


def train(args):
    if args.out.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out}")
    if args.engineering_pilot and args.steps > 3:
        raise ValueError("An engineering pilot is limited to three optimizer updates")
    if args.exploratory_data and not args.verify_build:
        raise ValueError("Exploratory-data training requires the reference and adapter verification gates")
    if bool(args.checkpoint_dir) != bool(args.checkpoint_every) or (
            args.checkpoint_every is not None and args.checkpoint_every <= 0):
        raise ValueError("Provide a checkpoint directory and a positive checkpoint interval together")
    if args.checkpoint_dir and args.checkpoint_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.checkpoint_dir}")
    if args.max_runtime_seconds is not None and args.max_runtime_seconds <= 0:
        raise ValueError("Maximum training runtime must be positive")
    import torch
    from peft import LoraConfig, get_peft_model
    from safetensors.torch import load_file, save_file
    from transformers import AutoTokenizer

    prepared = getattr(args, "edit_prepared", None)
    if prepared is None:
        raw_rows, data_receipt = load_rows(args.dataset, args.engineering_pilot, args.exploratory_data)
    else:
        raw_rows, data_receipt, _ = prepared
    max_length = args.max_length if args.max_length is not None else (2048 if args.dataset else 768)
    accumulate = args.accumulate if args.accumulate is not None else (4 if args.dataset else 1)
    if max_length <= 0:
        raise ValueError("Maximum length must be positive")
    if torch.cuda.device_count() != 1 or "L4" not in torch.cuda.get_device_name(0):
        raise RuntimeError("This registered pilot requires exactly one L4")
    torch.manual_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(args.base, local_files_only=True)
    rows = encode_training_rows(tokenizer, raw_rows, max_length, data_receipt)
    validation = [row for row in rows if row["split"] == "validation"]
    if args.validation_limit is not None:
        if args.validation_limit <= 0 or args.validation_limit > len(validation):
            raise ValueError("Validation limit must be positive and no larger than the validation split")
        validation = random.Random(43).sample(validation, args.validation_limit)
    training = [row for row in rows if row["split"] == "train"]
    if prepared is None:
        random.Random(42).shuffle(training)
    else:
        train_by_id = {row["id"]: row for row in training}
        training = [train_by_id[row_id] for row_id in prepared[2]]
    windows = list(training_windows(training, args.steps, accumulate))
    args.out.mkdir(parents=True, exist_ok=False)
    if prepared is None:
        (args.out / "synthetic_data.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in raw_rows), encoding="utf-8",
        )
    (args.out / "data_receipt.json").write_text(json.dumps({
        **data_receipt, "max_length": max_length, "accumulation": accumulate,
        "encoded_rows": len(rows),
        "supervised_tokens": sum(len(row["input_ids"]) - row["prefix"] for row in rows),
        "validation_rows_used": [row["id"] for row in validation],
        "sealed_test_used_for_loss": False,
    }, indent=2), encoding="utf-8")
    checks = None
    inputs = []
    initial_logits = []
    if args.verify_build:
        if __package__:
            from . import packed_lora_checks as checks
        else:
            import packed_lora_checks as checks
        inputs, reference = checks.reference_logits(args.base, tokenizer, args.out)
    base, coverage = load_text_model(args.base)
    if checks is not None:
        initial_logits = checks.probe_logits(base, inputs)
        checks.require_fidelity(reference, initial_logits, args.out)
        del reference
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    targets = lora_target_modules(base)
    if prepared is not None and (base.config.num_hidden_layers,
                                 base.config.num_kv_shared_layers) != (42, 18):
        raise RuntimeError("Evidence-to-edit requires the registered E4B q42/v24 architecture")
    print("LORA_TARGETS", {"modules": len(targets),
                           "q_proj": sum(name.endswith(".self_attn.q_proj") for name in targets),
                           "v_proj": sum(name.endswith(".self_attn.v_proj") for name in targets)},
          flush=True)
    model = get_peft_model(base, LoraConfig(
        r=8, lora_alpha=4, lora_dropout=0.0, bias="none", task_type="CAUSAL_LM",
        target_modules=targets,
    ))
    if checks is not None:
        checks.require_equivalence(initial_logits, checks.probe_logits(model, inputs),
                                   args.out, "zero_adapter_equivalence.json")
    trainable = [(name, parameter) for name, parameter in model.named_parameters()
                 if parameter.requires_grad]
    if prepared is not None and (len(trainable) != 132 or any(
        not any(f".{target}.lora_{side}." in name for target in ("q_proj", "v_proj") for side in "AB")
        for name, _ in trainable
    )):
        raise RuntimeError("Evidence-to-edit requires exactly 132 q/v LoRA tensors")
    parameters = [parameter for _, parameter in trainable]
    optimizer = torch.optim.AdamW(parameters, lr=1e-5, betas=(0.9, 0.999), eps=1e-8, weight_decay=0.01)
    cap = float(base.config.final_logit_softcapping)

    def loss_sum(row):
        ids = torch.tensor([row["input_ids"]], device="cuda")
        prefix = row["prefix"]
        hidden = base.model(input_ids=ids, use_cache=False).last_hidden_state
        logits = torch.nn.functional.linear(hidden[:, prefix - 1:-1], base.lm_head.weight)
        logits = cap * torch.tanh(logits.float() / cap)
        return torch.nn.functional.cross_entropy(logits.flatten(0, 1), ids[:, prefix:].flatten(),
                                                 reduction="sum")

    model.eval()
    validation_tokens = sum(len(row["input_ids"]) - row["prefix"] for row in validation)
    with torch.no_grad():
        before = sum(float(loss_sum(row)) for row in validation) / validation_tokens
    if not math.isfinite(before):
        raise RuntimeError("Nonfinite validation loss before training")
    model.train()
    curve = []
    training_started = time.monotonic()
    for step, (window, tokens) in enumerate(windows, 1):
        if (args.max_runtime_seconds is not None and curve
                and time.monotonic() - training_started >= args.max_runtime_seconds):
            print("LORA_TRAINING_BUDGET_REACHED", {"completed_updates": len(curve)}, flush=True)
            break
        update_started = time.monotonic()
        optimizer.zero_grad(set_to_none=True)
        observed_loss = backward_window(window, tokens, loss_sum)
        grads = [parameter.grad for parameter in parameters if parameter.grad is not None]
        if (len(grads) != len(parameters) or not all(torch.isfinite(grad).all() for grad in grads)
                or not any(torch.count_nonzero(grad) for grad in grads)):
            raise RuntimeError("Missing, nonfinite or all-zero LoRA gradients")
        norm = torch.nn.utils.clip_grad_norm_(parameters, 1.0)
        if not math.isfinite(float(norm)):
            raise RuntimeError("Nonfinite gradient norm")
        optimizer.step()
        item = {"step": step, "loss": observed_loss, "gradient_norm": float(norm),
                "examples": len(window), "supervised_tokens": tokens}
        if prepared is not None:
            torch.cuda.synchronize()
            item["elapsed_seconds"] = time.monotonic() - update_started
        curve.append(item)
        with (args.out / "curve.jsonl").open("a") as stream:
            stream.write(json.dumps(item) + "\n")
        print("LORA_UPDATE", item, flush=True)
        if args.checkpoint_dir and step % args.checkpoint_every == 0:
            save_training_checkpoint(model, args.checkpoint_dir, step)
    if not curve:
        raise TimeoutError("Training budget expired before the first optimizer update")
    model.eval()
    with torch.no_grad():
        after = sum(float(loss_sum(row)) for row in validation) / validation_tokens
    if not math.isfinite(after):
        raise RuntimeError("Nonfinite validation loss after training")
    verification = {"requested": args.verify_build, "served_adapter_verified": False}
    if checks is not None:
        from peft import PeftModel

        updated_logits = checks.probe_logits(model, inputs)
        with model.disable_adapter():
            disabled_logits = checks.probe_logits(model, inputs)
        effect = checks.compare_logits(disabled_logits, updated_logits)
        effect["passed"] = effect["max_absolute_logit_difference"] > 0
        checks.save_report(args.out, "adapter_effect.json", effect)
        if not effect["passed"]:
            raise RuntimeError("Optimizer updates produced no measured adapter-on/off logit effect")
        native_adapter = args.out / "native_adapter"
        model.save_pretrained(native_adapter, safe_serialization=True)
        unloaded = model.unload()
        model = PeftModel.from_pretrained(unloaded, native_adapter, is_trainable=False)
        checks.require_equivalence(updated_logits, checks.probe_logits(model, inputs),
                                   args.out, "reload_equivalence.json")
        verification.update(reference_fidelity=True, zero_adapter_equivalence=True,
                            adapter_effect=True, native_reload_equivalence=True)
    adapter = args.out / "adapter"
    model.save_pretrained(adapter, safe_serialization=True)
    path = adapter / "adapter_model.safetensors"
    tensors = load_file(path)
    mapped = {}
    for name, tensor in tensors.items():
        prefix = "base_model.model.model.layers."
        if not name.startswith(prefix) or not torch.isfinite(tensor).all():
            raise ValueError(f"Unexpected adapter tensor: {name}")
        mapped[name.replace(prefix, "base_model.model.model.language_model.layers.", 1)] = tensor.to(torch.bfloat16)
    save_file(mapped, path)
    config_path = adapter / "adapter_config.json"
    config = json.loads(config_path.read_text())
    config["target_modules"] = [name.replace("model.layers.", "model.language_model.layers.", 1)
                                for name in config["target_modules"]]
    config["base_model_name_or_path"] = "google/gemma-4-E4B-it-qat-w4a16-ct"
    config_path.write_text(json.dumps(config, indent=2))
    report = {
        "purpose": ("evidence-to-edit training, NOT a repair or solve-rate result" if prepared is not None else
                    "exploratory synthetic tool-state training, NOT a capability or solve-rate result"
                    if args.exploratory_data else
                    "synthetic tool-state engineering pilot, NOT a capability or solve-rate result"),
        "validation": ("scenario-family holdouts" if args.dataset or prepared is not None
                       else "held-out wording indices, not held-out repair mechanisms"),
        "data": data_receipt, "loss_normalization": "assistant tokens per accumulation window",
        "validation_nll_before": before, "validation_nll_after": after,
        "validation_examples": len(validation),
        "steps": len(curve), "adapter_tensor_count": len(mapped), "coverage": coverage,
        "peak_cuda_bytes": torch.cuda.max_memory_allocated(),
        "adapter_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "served_adapter_verified": False,
        "engineering_verification": verification,
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=2))
    print("ADAPTER_EXPORTED_NOT_SERVING_VALIDATED", report, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--steps", type=int, default=3)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--max-length", type=int)
    parser.add_argument("--accumulate", type=int)
    parser.add_argument("--engineering-pilot", action="store_true")
    parser.add_argument("--exploratory-data", action="store_true")
    parser.add_argument("--validation-limit", type=int)
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--checkpoint-every", type=int)
    parser.add_argument("--max-runtime-seconds", type=int)
    parser.add_argument("--verify-build", action="store_true")
    train(parser.parse_args())
