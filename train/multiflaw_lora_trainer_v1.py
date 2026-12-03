"""Multi-flaw E4B LoRA trainer v1 (spec: train/MULTIFLAW_LORA_SPEC.md).

Trains on the pre-tokenised 81-record projection (encoding.json + data.jsonl), with a fixed by-repository split,
r16/alpha8 adapters on every q/k/v/o/gate/up/down projection that exists, accumulation, epochs, warmup + cosine LR,
OOM-skip, live status.json, resumable checkpoints and a serving-format export.
"""

import argparse
import gc
import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import time

if __package__:
    from . import chunked_repair_loss_v1 as chunked_loss
    from . import packed_lora_checks, packed_memory_lora
else:
    import chunked_repair_loss_v1 as chunked_loss
    import packed_lora_checks
    import packed_memory_lora

ATTN = ("q_proj", "k_proj", "v_proj", "o_proj")
MLP = ("gate_proj", "up_proj", "down_proj")
DEFAULT_VAL_GROUPS = "dateutil/dateutil,pyeve/cerberus,ianare/exif-py"
DEFAULT_EXCLUDE = "babel-1132"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_rows(data_path, encoding_path, val_groups, exclude, max_length):
    """Join pre-tokenised rows to their source group and apply the fixed split."""
    data_sha = sha256_file(data_path)
    encoding = json.loads(Path(encoding_path).read_text(encoding="utf-8"))
    signed = encoding.get("signature", {}).get("data_sha256")
    if signed != data_sha:
        raise ValueError(f"encoding.json signature {signed} does not match data.jsonl {data_sha}")
    groups = {}
    for line in Path(data_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            groups[row["id"]] = row["source_group"]
    train, validation, skipped = [], [], []
    for row in encoding["rows"]:
        rid, ids, prefix = row["id"], row["input_ids"], row["prefix"]
        if rid not in groups:
            raise ValueError(f"Encoded row {rid} missing from data.jsonl")
        if type(prefix) is not int or not 0 < prefix < len(ids):
            raise ValueError(f"Invalid prefix for {rid}")
        if rid in exclude:
            skipped.append({"id": rid, "reason": "excluded"})
            continue
        if len(ids) > max_length:
            skipped.append({"id": rid, "reason": f"length {len(ids)} > {max_length}"})
            continue
        split = "validation" if groups[rid] in val_groups else "train"
        item = {"id": rid, "input_ids": ids, "prefix": prefix, "split": split, "group": groups[rid]}
        (validation if split == "validation" else train).append(item)
    if not train or not validation:
        raise ValueError(f"Empty split: train={len(train)} validation={len(validation)}")
    receipt = {
        "data_sha256": data_sha,
        "encoding_sha256": sha256_file(encoding_path),
        "train_ids": [r["id"] for r in train],
        "validation_ids": [r["id"] for r in validation],
        "skipped": skipped,
        "train_target_tokens": sum(len(r["input_ids"]) - r["prefix"] for r in train),
        "validation_target_tokens": sum(len(r["input_ids"]) - r["prefix"] for r in validation),
        "train_full_tokens": sum(len(r["input_ids"]) for r in train),
    }
    return train, validation, receipt


def plan_windows(train, epochs, accumulate, seed):
    """Seeded per-epoch shuffle, windows of `accumulate` rows (last partial window kept)."""
    windows = []
    for epoch in range(epochs):
        order = list(train)
        random.Random(seed + epoch).shuffle(order)
        for start in range(0, len(order), accumulate):
            windows.append((epoch, order[start:start + accumulate]))
    return windows


def lr_at(update, total, base_lr, warmup_frac, floor_frac):
    warmup = max(1, round(total * warmup_frac))
    if update < warmup:
        return base_lr * (update + 1) / warmup
    progress = (update - warmup) / max(1, total - warmup)
    return base_lr * (floor_frac + (1 - floor_frac) * 0.5 * (1 + math.cos(math.pi * progress)))


def select_targets(model, kinds):
    """Every existing q/k/v/o/gate/up/down Linear in the text layers (shared-KV layers have no k/v)."""
    import torch

    wanted = tuple(f".{k}" for k in kinds)
    names = [name for name, module in model.named_modules()
             if name.startswith("model.layers.") and name.endswith(wanted)
             and isinstance(module, torch.nn.Linear)]
    counts = {k: sum(n.endswith("." + k) for n in names) for k in kinds}
    layers = model.config.num_hidden_layers
    for k in kinds:
        if k in ("q_proj", "o_proj", *MLP) and counts[k] != layers:
            raise RuntimeError(f"Expected {layers} {k} modules, found {counts[k]}")
    return names, counts


def offload_per_layer_embeddings(base):
    """Move the frozen E4B per-layer embedding table (262144 x 10752 bf16, 5.6 GB) to CPU.

    It is only a lookup (no LoRA, no gradient), so the ids go to CPU and the looked-up rows come back to the GPU.
    """
    import torch

    module = getattr(base.model, "embed_tokens_per_layer", None)
    if module is None:
        print("MF_NO_PER_LAYER_EMBEDDINGS (nothing to offload)", flush=True)
        return
    if any(p.requires_grad for p in module.parameters()):
        raise RuntimeError("Per-layer embeddings unexpectedly trainable")
    device = next(module.parameters()).device
    module.to("cpu")
    module.register_forward_pre_hook(lambda m, args: tuple(a.cpu() if torch.is_tensor(a) else a for a in args))
    module.register_forward_hook(lambda m, args, out: out.to(device, non_blocking=True))
    torch.cuda.empty_cache()


def target_tokens(rows):
    return sum(len(r["input_ids"]) - r["prefix"] for r in rows)


def validation_nll(base, rows):
    import torch

    with torch.no_grad():
        total = sum(float(chunked_loss.loss_sum(base, r)) for r in rows)
    value = total / target_tokens(rows)
    if not math.isfinite(value):
        raise RuntimeError("Nonfinite validation loss")
    return value


def export_serving(model, directory, kinds):
    """Save PEFT adapter, then rename tensors to the served `model.language_model.layers.` layout."""
    import torch
    from safetensors.torch import load as load_bytes, save_file

    if directory.exists():
        shutil.rmtree(directory)
    model.save_pretrained(directory, safe_serialization=True)
    path = directory / "adapter_model.safetensors"
    tensors = load_bytes(path.read_bytes())  # no memory map, so the file can be rewritten in place
    prefix = "base_model.model.model.layers."
    mapped = {}
    for name, tensor in tensors.items():
        if not name.startswith(prefix) or not torch.isfinite(tensor).all():
            raise ValueError(f"Unexpected adapter tensor: {name}")
        mapped[name.replace(prefix, "base_model.model.model.language_model.layers.", 1)] = \
            tensor.to(torch.bfloat16).contiguous()
    save_file(mapped, path)
    config_path = directory / "adapter_config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["target_modules"] = sorted(kinds)
    config["base_model_name_or_path"] = "google/gemma-4-E4B-it-qat-w4a16-ct"
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return {"tensors": len(mapped), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def write_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    tmp.replace(path)


def latest_checkpoint(directory):
    done = sorted(p for p in directory.glob("step_*") if (p / "state.pt").is_file()
                  and (p / "checkpoint.json").is_file())
    return done[-1] if done else None


def train(args):
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model, set_peft_model_state_dict

    kinds = [k.strip() for k in args.targets.split(",") if k.strip()]
    bad = [k for k in kinds if k not in ATTN + MLP]
    if bad:
        raise ValueError(f"Unknown target kinds: {bad}")
    val_groups = {g.strip() for g in args.val_groups.split(",") if g.strip()}
    exclude = {g.strip() for g in args.exclude.split(",") if g.strip()}
    train_rows, val_rows, data_receipt = load_rows(
        args.data, args.encoding, val_groups, exclude, args.max_length)
    windows = plan_windows(train_rows, args.epochs, args.accumulate, args.seed)
    total = len(windows)
    per_epoch = math.ceil(len(train_rows) / args.accumulate)
    print("MF_DATA", json.dumps({k: v for k, v in data_receipt.items() if not k.endswith("_ids")}),
          f"train={len(train_rows)} validation={len(val_rows)} updates={total}", flush=True)
    if args.dry_run:
        print("MF_DRY_RUN_OK", json.dumps({"updates": total, "per_epoch": per_epoch,
                                          "first_window": [r["id"] for r in windows[0][1]]}), flush=True)
        return

    out = args.out
    ckpt_dir = out / "checkpoints"
    resume_from = latest_checkpoint(ckpt_dir) if args.resume and ckpt_dir.exists() else None
    if out.exists() and not args.resume:
        raise FileExistsError(f"Refusing to overwrite {out}; use a new RUN_TAG or --resume")
    out.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(exist_ok=True)
    settings = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    if resume_from is None:
        write_json(out / "data_receipt.json", data_receipt)
        write_json(out / "settings.json", settings)

    if torch.cuda.device_count() != 1:
        raise RuntimeError(f"Expected exactly one GPU, found {torch.cuda.device_count()}")
    gpu = torch.cuda.get_device_name(0)
    gpu_bytes = torch.cuda.get_device_properties(0).total_memory
    print("MF_GPU", gpu, round(gpu_bytes / 2**30, 1), "GiB", flush=True)
    if gpu_bytes < args.min_gpu_gib * 2**30:
        raise RuntimeError(f"Need a GPU with at least {args.min_gpu_gib} GiB (L4 or larger)")
    torch.manual_seed(args.seed)
    torch.cuda.reset_peak_memory_stats()

    t0 = time.monotonic()
    base, coverage = packed_memory_lora.load_text_model(args.base)
    print("MF_BASE_LOADED", round(time.monotonic() - t0, 1), "s",
          "allocated", round(torch.cuda.memory_allocated() / 2**30, 2), "GiB", flush=True)
    if args.offload_per_layer_embeddings:
        offload_per_layer_embeddings(base)
        print("MF_PER_LAYER_EMBEDDINGS_ON_CPU allocated", round(torch.cuda.memory_allocated() / 2**30, 2),
              "GiB", flush=True)
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    targets, counts = select_targets(base, kinds)
    print("MF_TARGETS", json.dumps(counts), "modules", len(targets), flush=True)
    model = get_peft_model(base, LoraConfig(
        r=args.rank, lora_alpha=args.alpha, lora_dropout=args.dropout, bias="none",
        task_type="CAUSAL_LM", target_modules=targets))
    params = [p for p in model.parameters() if p.requires_grad]
    n_params = sum(p.numel() for p in params)
    print("MF_TRAINABLE", len(params), "tensors", n_params, "params", flush=True)
    optimizer = torch.optim.AdamW(params, lr=args.lr, betas=(0.9, 0.999), eps=1e-8,
                                  weight_decay=args.weight_decay)

    probe_inputs = packed_lora_checks.reference_inputs(
        __import__("transformers").AutoTokenizer.from_pretrained(args.base, local_files_only=True))

    start_update = 0
    skipped_windows = []
    if resume_from is not None:
        state = torch.load(resume_from / "state.pt", map_location="cuda", weights_only=False)
        set_peft_model_state_dict(model, state["adapter"])
        optimizer.load_state_dict(state["optimizer"])
        start_update = state["update"]
        skipped_windows = state.get("skipped_windows", [])
        torch.set_rng_state(state["cpu_rng"].cpu())
        print("MF_RESUMED", str(resume_from), "at update", start_update, flush=True)
    else:
        model.eval()
        before = validation_nll(base, val_rows)
        with (out / "val.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"update": 0, "epoch": 0, "validation_nll": before}) + "\n")
        print("MF_VAL", {"update": 0, "validation_nll": before}, flush=True)

    def save_checkpoint(update, epoch):
        directory = ckpt_dir / f"step_{update:06d}"
        exported = export_serving(model, directory / "adapter", kinds)
        from peft import get_peft_model_state_dict
        torch.save({"adapter": get_peft_model_state_dict(model), "optimizer": optimizer.state_dict(),
                    "update": update, "epoch": epoch, "skipped_windows": skipped_windows,
                    "cpu_rng": torch.get_rng_state()}, directory / "state.pt.tmp")
        (directory / "state.pt.tmp").replace(directory / "state.pt")
        write_json(directory / "checkpoint.json", {"update": update, "epoch": epoch, **exported})
        print("MF_CHECKPOINT", update, exported, flush=True)

    model.train()
    train_started = time.monotonic()
    done_this_session = 0
    stopped_at = None
    for update in range(start_update, total):
        epoch, window = windows[update]
        if time.monotonic() - train_started >= args.max_runtime_seconds:
            print("MF_TIME_BUDGET_REACHED", update, flush=True)
            save_checkpoint(update, epoch)
            stopped_at = update
            break
        for group in optimizer.param_groups:
            group["lr"] = lr_at(update, total, args.lr, args.warmup, args.lr_floor)
        optimizer.zero_grad(set_to_none=True)
        tokens = target_tokens(window)
        step_t = time.monotonic()
        oom_row = None
        loss = 0.0
        for row in window:
            try:
                value = chunked_loss.loss_sum(base, row) / tokens
                if not torch.isfinite(value):
                    raise RuntimeError(f"Nonfinite loss on {row['id']}")
                loss += float(value.detach())
                value.backward()
            except torch.cuda.OutOfMemoryError:
                oom_row = row["id"]
            value = None
            if oom_row:
                break
        if oom_row:
            # Release the failed graph outside the except block (the traceback pins its tensors), then clear cache.
            optimizer.zero_grad(set_to_none=True)
            gc.collect()
            torch.cuda.empty_cache()
            skipped_windows.append({"update": update, "ids": [r["id"] for r in window], "oom_row": oom_row,
                                    "oom_row_tokens": next(len(r["input_ids"]) for r in window
                                                           if r["id"] == oom_row),
                                    "allocated_gib_after_cleanup": round(torch.cuda.memory_allocated() / 2**30, 2)})
            print("MF_OOM_SKIP", skipped_windows[-1], flush=True)
            if len(skipped_windows) > max(1, total // 10):
                raise RuntimeError("More than 10% of windows hit OOM; lower max length or use a larger GPU")
            continue
        grads = [p.grad for p in params]
        if not all(g is not None and torch.isfinite(g).all() for g in grads):
            raise RuntimeError("Missing or nonfinite LoRA gradients")
        norm = float(torch.nn.utils.clip_grad_norm_(params, 1.0))
        if not math.isfinite(norm) or norm == 0.0:
            raise RuntimeError(f"Bad gradient norm {norm}")
        optimizer.step()
        done_this_session += 1
        elapsed = time.monotonic() - train_started
        eta = elapsed / done_this_session * (total - update - 1)
        item = {"update": update + 1, "total": total, "epoch": epoch + 1,
                "loss_per_target_token": round(loss, 5), "grad_norm": round(norm, 4),
                "lr": optimizer.param_groups[0]["lr"], "examples": len(window), "target_tokens": tokens,
                "full_tokens": sum(len(r["input_ids"]) for r in window),
                "step_seconds": round(time.monotonic() - step_t, 1),
                "peak_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2)}
        with (out / "curve.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(item) + "\n")
        write_json(out / "status.json", {**item, "state": "training", "eta_seconds": round(eta),
                                         "skipped_windows": len(skipped_windows), "gpu": gpu})
        print(f"MF_UPDATE {update + 1}/{total} ep{epoch + 1} loss={loss:.4f} gn={norm:.3f} "
              f"lr={item['lr']:.2e} t={item['step_seconds']}s peak={item['peak_gib']}GiB "
              f"eta={eta / 60:.1f}min", flush=True)
        epoch_end = update + 1 == total or windows[update + 1][0] != epoch
        if epoch_end:
            model.eval()
            nll = validation_nll(base, val_rows)
            model.train()
            with (out / "val.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"update": update + 1, "epoch": epoch + 1, "validation_nll": nll}) + "\n")
            print("MF_VAL", {"update": update + 1, "epoch": epoch + 1, "validation_nll": nll}, flush=True)
        if epoch_end or (update + 1) % args.checkpoint_every == 0:
            save_checkpoint(update + 1, epoch + 1)

    completed = (stopped_at if stopped_at is not None else total) - len(skipped_windows)
    model.eval()
    updated = packed_lora_checks.probe_logits(model, probe_inputs)
    with model.disable_adapter():
        disabled = packed_lora_checks.probe_logits(model, probe_inputs)
    effect = packed_lora_checks.compare_logits(disabled, updated)
    print("MF_ADAPTER_EFFECT", effect, flush=True)
    if effect["max_absolute_logit_difference"] <= 0:
        raise RuntimeError("Adapter has no measurable effect on logits")
    final = out / "adapter"
    exported = export_serving(model, final, kinds)
    native = out / "_native_reload_check"
    model.save_pretrained(native, safe_serialization=True)
    reloaded = PeftModel.from_pretrained(model.unload(), native, is_trainable=False)
    equivalence = packed_lora_checks.compare_logits(updated, packed_lora_checks.probe_logits(reloaded, probe_inputs))
    shutil.rmtree(native)
    print("MF_RELOAD_EQUIVALENCE", equivalence, flush=True)
    if equivalence["max_absolute_logit_difference"] > 0.05:
        raise RuntimeError("Reloaded adapter differs from the trained adapter")
    vals = [json.loads(l) for l in (out / "val.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    report = {
        "spec": "train/MULTIFLAW_LORA_SPEC.md",
        "purpose": "experimental multi-flaw E4B LoRA; not a solve-rate result until evaluated",
        "settings": settings, "data": data_receipt, "gpu": gpu,
        "targets": counts, "trainable_params": n_params,
        "updates_planned": total, "skipped_windows": skipped_windows, "completed_updates": completed,
        "stopped_early_at_update": stopped_at,
        "validation": vals, "adapter_effect": effect, "reload_equivalence": equivalence,
        "adapter": exported, "peak_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "coverage": coverage, "serving_validated": False,
    }
    write_json(out / "report.json", report)
    write_json(out / "status.json", {"state": "done", "updates": total, "validation": vals,
                                     "adapter_sha256": exported["sha256"]})
    print("MF_DONE", json.dumps({"validation": vals, "adapter": exported}), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--encoding", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--alpha", type=float, default=8)
    p.add_argument("--dropout", type=float, default=0.0)
    p.add_argument("--targets", default="q_proj,k_proj,v_proj,o_proj,gate_proj,up_proj,down_proj")
    p.add_argument("--lr", type=float, default=2e-5)
    p.add_argument("--weight-decay", type=float, default=0.01)
    p.add_argument("--warmup", type=float, default=0.05)
    p.add_argument("--lr-floor", type=float, default=0.1)
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--accumulate", type=int, default=4)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-length", type=int, default=12100)
    p.add_argument("--checkpoint-every", type=int, default=6)
    p.add_argument("--max-runtime-seconds", type=int, default=3 * 3600)
    p.add_argument("--val-groups", default=DEFAULT_VAL_GROUPS)
    p.add_argument("--exclude", default=DEFAULT_EXCLUDE)
    p.add_argument("--min-gpu-gib", type=float, default=22)
    p.add_argument("--offload-per-layer-embeddings", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    if not args.dry_run and (args.base is None or args.out is None):
        p.error("--base and --out are required unless --dry-run")
    for name in ("rank", "epochs", "accumulate", "checkpoint_every", "max_length"):
        if getattr(args, name) <= 0:
            p.error(f"--{name.replace('_', '-')} must be positive")
    train(args)


if __name__ == "__main__":
    main()
