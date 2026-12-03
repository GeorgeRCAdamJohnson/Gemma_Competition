"""Unregistered CPU-development components, not a runnable training recipe.

The frozen trainer has no loss injection point.  A separately registered
entrypoint and trainer must integrate these components before any training.
"""

from . import audit_task_specific_corpus, chunked_repair_loss_v1, packed_memory_lora


def audit_development_rows(rows, surface, tokenizer, sequence_cap):
    """Run the existing task-specific structural audit without granting admission."""
    model_rows, encoded, receipt = audit_task_specific_corpus.audit_rows(
        rows, surface, tokenizer, sequence_cap
    )
    receipt = {
        **receipt,
        "loss_version": chunked_repair_loss_v1.LOSS_VERSION,
        "chunk_tokens": chunked_repair_loss_v1.CHUNK_TOKENS,
        "max_target_tokens": max(
            len(row["input_ids"]) - row["prefix"] for row in encoded.values()
        ),
    }
    return model_rows, encoded, receipt


def _target_tokens(rows, split):
    if not rows:
        raise ValueError(f"Empty {split} rows")
    total = 0
    for row in rows:
        ids = row["input_ids"]
        prefix = row["prefix"]
        if row.get("split") != split or type(prefix) is not int or not 0 < prefix < len(ids):
            raise ValueError(f"Invalid {split} row or supervised-token boundary")
        total += len(ids) - prefix
    return total


def backward_training_window(base, window):
    """Backpropagate target-token-weighted loss; never perform an optimizer update."""
    import torch

    tokens = _target_tokens(window, "train")
    if not torch.is_grad_enabled():
        raise RuntimeError("Training-window backward requires gradients enabled")
    loss = packed_memory_lora.backward_window(
        window, tokens, lambda row: chunked_repair_loss_v1.loss_sum(base, row)
    )
    return loss, tokens


def validation_nll(base, rows):
    """Compute target-token-weighted validation NLL with no gradient recording."""
    import math
    import torch

    tokens = _target_tokens(rows, "validation")
    with torch.no_grad():
        value = sum(float(chunked_repair_loss_v1.loss_sum(base, row)) for row in rows) / tokens
    if not math.isfinite(value):
        raise RuntimeError("Nonfinite validation loss")
    return value, tokens
