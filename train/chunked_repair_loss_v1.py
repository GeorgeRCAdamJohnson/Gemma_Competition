"""Versioned target-only loss with checkpointed vocabulary projections."""

CHUNK_TOKENS = 512
LOSS_VERSION = "checkpointed-target-chunks-v1"


def loss_sum(base, row):
    import torch
    from torch.utils.checkpoint import checkpoint

    ids = torch.tensor([row["input_ids"]], device=base.lm_head.weight.device)
    prefix = row["prefix"]
    if type(prefix) is not int or not 0 < prefix < ids.shape[1]:
        raise ValueError("Invalid supervised-token boundary")
    hidden = base.model(input_ids=ids, use_cache=False).last_hidden_state
    cap = float(base.config.final_logit_softcapping)

    def chunk_loss(states, targets, weight):
        logits = torch.nn.functional.linear(states, weight)
        logits = cap * torch.tanh(logits.float() / cap)
        return torch.nn.functional.cross_entropy(logits.flatten(0, 1), targets.flatten(),
                                                 reduction="sum")

    losses = []
    for start in range(prefix, ids.shape[1], CHUNK_TOKENS):
        end = min(start + CHUNK_TOKENS, ids.shape[1])
        args = (hidden[:, start - 1:end - 1], ids[:, start:end], base.lm_head.weight)
        if torch.is_grad_enabled():
            losses.append(checkpoint(chunk_loss, *args, use_reentrant=False))
        else:
            losses.append(chunk_loss(*args))
    return torch.stack(losses).sum()
