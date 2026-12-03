"""Numerical gates for the packed-text LoRA engineering build."""
import gc
import json


PROMPTS = (
    "List four prime numbers and explain in detail how you checked whether the last number was actually prime.",
    "A queue holds three records. Describe appending a fourth record without changing earlier records.",
    "Explain what a function should do when an optional argument is None rather than zero.",
    "Describe a minimal Python function that returns a new sorted list and preserves its input.",
    "A file read succeeded after a failed replacement. Explain which source version matters now.",
    "Give a short Python example of handling a missing dictionary key without accidentally masking other exceptions.",
    "Explain clearly why a historical traceback should not be assumed to describe the current workspace and files.",
    "A verifier rejected a change. Describe the difference between rejection and a successful submission.",
)


def save_report(directory, name, report):
    (directory / name).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(name, report, flush=True)


def reference_inputs(tokenizer):
    inputs = []
    for index, prompt in enumerate(PROMPTS):
        ids = tokenizer(prompt, return_tensors="pt")["input_ids"]
        if ids.shape[1] < 16:
            raise ValueError(f"Reference prompt {index} contains only {ids.shape[1]} tokens; need at least16")
        inputs.append(ids)
    return inputs


def reference_logits(directory, tokenizer, output):
    import torch
    from transformers import CompressedTensorsConfig, Gemma4ForConditionalGeneration

    inputs = reference_inputs(tokenizer)
    raw = json.loads((directory / "config.json").read_text())
    quantization = CompressedTensorsConfig(**{**raw["quantization_config"], "run_compressed": False})
    print("REFERENCE_LOAD_START supported Transformers loader; local checkpoint only", flush=True)
    reference = Gemma4ForConditionalGeneration.from_pretrained(
        directory, local_files_only=True, dtype=torch.bfloat16, device_map="cpu",
        quantization_config=quantization, attn_implementation="sdpa",
    )
    reference.eval()
    reference.requires_grad_(False)
    reference.model.language_model.to("cuda")
    reference.lm_head.to("cuda")
    expected = []
    with torch.inference_mode():
        for ids in inputs:
            expected.append(reference(input_ids=ids.to("cuda"), use_cache=False, logits_to_keep=16).logits.cpu())
    del reference
    gc.collect()
    torch.cuda.empty_cache()
    save_report(output, "reference_receipt.json", {
        "loader": "Gemma4ForConditionalGeneration.from_pretrained, run_compressed=False",
        "prompts": list(PROMPTS), "positions_per_prompt": 16,
        "warning": "Teacher-forced next-token distributions, not repair evaluations.",
    })
    return inputs, expected


def probe_logits(model, inputs):
    import torch

    model.eval()
    with torch.inference_mode():
        return [model(input_ids=ids.to("cuda"), use_cache=False, logits_to_keep=16).logits.cpu()
                for ids in inputs]


def compare_logits(expected, actual):
    import torch

    if not expected or len(expected) != len(actual):
        raise ValueError("Mismatched numerical probe count")
    same = positions = 0
    kl_sum = maximum = 0.0
    for left, right in zip(expected, actual):
        if left.shape != right.shape or not torch.isfinite(left).all() or not torch.isfinite(right).all():
            raise ValueError("Mismatched/nonfinite numerical probe logits")
        same += int((left.argmax(-1) == right.argmax(-1)).sum())
        count = left.shape[0] * left.shape[1]
        positions += count
        left_log = left.float().log_softmax(-1)
        right_log = right.float().log_softmax(-1)
        kl_sum += float((left_log.exp() * (left_log - right_log)).sum(-1).sum())
        maximum = max(maximum, float((left.float() - right.float()).abs().max()))
    return {"top1_agreement": same / positions, "mean_kl": kl_sum / positions,
            "max_absolute_logit_difference": maximum, "positions": positions}


def require_fidelity(expected, actual, output):
    report = compare_logits(expected, actual)
    report["passed"] = report["top1_agreement"] >= 0.99 and report["mean_kl"] <= 1e-3
    save_report(output, "fidelity.json", report)
    if not report["passed"]:
        raise RuntimeError("Packed-text reconstruction failed the preregistered reference fidelity gate")
    return report


def require_equivalence(expected, actual, output, name):
    report = compare_logits(expected, actual)
    report["passed"] = report["max_absolute_logit_difference"] <= 0.05
    save_report(output, name, report)
    if not report["passed"]:
        raise RuntimeError(f"Adapter numerical equivalence gate failed: {name}")
    return report
