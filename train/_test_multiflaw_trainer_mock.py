"""Local mock run of multiflaw_lora_trainer_v1 with a tiny Gemma3 text model on the real encoded rows.

Exercises: data split, target selection (one layer without k/v, like E4B shared-KV layers), PEFT wrap, chunked loss,
accumulation, LR schedule, OOM-skip path not hit, checkpoints, time-budget stop, resume, export, reload check.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import multiflaw_lora_trainer_v1 as mf  # noqa: E402
import packed_lora_checks  # noqa: E402
import packed_memory_lora  # noqa: E402


def tiny_model(_directory):
    from transformers import Gemma3ForCausalLM, Gemma3TextConfig

    cfg = Gemma3TextConfig(vocab_size=262144, hidden_size=64, intermediate_size=128, num_hidden_layers=2,
                           num_attention_heads=2, num_key_value_heads=1, head_dim=32,
                           final_logit_softcapping=30.0, tie_word_embeddings=True,
                           max_position_embeddings=16384, sliding_window=512)
    cfg._attn_implementation = "sdpa"
    torch.manual_seed(0)
    model = Gemma3ForCausalLM(cfg).to(torch.bfloat16).cuda()
    # Mimic E4B shared-KV layers: the last layer has no k/v projection modules.
    class NotLinear(torch.nn.Module):
        def __init__(self, inner):
            super().__init__()
            self.inner = inner

        def forward(self, x):
            return self.inner(x)

    attn = model.model.layers[1].self_attn
    attn.k_proj = NotLinear(attn.k_proj)
    attn.v_proj = NotLinear(attn.v_proj)
    model.requires_grad_(False)
    return model, {"mock": True}


def patched_inputs(_tokenizer):
    g = torch.Generator().manual_seed(1)
    return [torch.randint(0, 262144, (1, 24), generator=g) for _ in range(3)]


def run(extra):
    root = HERE.parent / "Outputs" / "selected-training-mechanisms-projection-20261124-v1"
    argv = ["--base", "unused", "--data", str(root / "data.jsonl"), "--encoding", str(root / "encoding.json"),
            "--out", str(OUT), "--min-gpu-gib", "4", "--max-length", "5200", "--epochs", "2",
            "--accumulate", "4", "--checkpoint-every", "3", *extra]
    sys.argv = ["mf", *argv]
    mf.main()


if __name__ == "__main__":
    OUT = HERE.parent / "Outputs" / "_mock_multiflaw_run"
    if OUT.exists():
        shutil.rmtree(OUT)
    packed_memory_lora.load_text_model = tiny_model
    packed_lora_checks.reference_inputs = patched_inputs
    import transformers
    transformers.AutoTokenizer.from_pretrained = staticmethod(lambda *a, **k: None)
    # Session 1: stop on the time budget after a few updates.
    run(["--max-runtime-seconds", "8"])
    s1 = json.loads((OUT / "report.json").read_text())
    print("SESSION1", s1["completed_updates"], s1["stopped_early_at_update"])
    (OUT / "report.json").unlink()
    # Session 2: resume to the end.
    run(["--resume"])
    rep = json.loads((OUT / "report.json").read_text())
    curve = [json.loads(l) for l in (OUT / "curve.jsonl").read_text().splitlines()]
    cfg = json.loads((OUT / "adapter" / "adapter_config.json").read_text())
    from safetensors.torch import load_file
    names = list(load_file(OUT / "adapter" / "adapter_model.safetensors"))
    print("UPDATES", [c["update"] for c in curve])
    print("VAL", rep["validation"])
    print("TARGETS", rep["targets"], "TENSORS", len(names), names[0])
    print("CFG", cfg["target_modules"], cfg["r"], cfg["lora_alpha"])
    print("CHECKPOINTS", sorted(p.name for p in (OUT / "checkpoints").iterdir()))
    assert [c["update"] for c in curve] == sorted(set(c["update"] for c in curve)), "duplicate updates"
    assert curve[-1]["update"] == rep["updates_planned"]
    assert all(n.startswith("base_model.model.model.language_model.layers.") for n in names)
    print("MOCK_OK")
