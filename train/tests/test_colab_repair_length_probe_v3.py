import copy
import json
import time
from types import SimpleNamespace

import pytest
import torch

from train import build_colab_repair_length_probe_v3 as builder
from train import chunked_repair_loss_v1 as chunked
from train import colab_repair_length_probe as v2
from train import colab_repair_length_probe_v3 as probe


@pytest.mark.parametrize("targets", [1, 512, 513, 1025])
@pytest.mark.parametrize("dtype", [torch.float32, torch.bfloat16])
def test_chunked_loss_and_gradients_match_frozen_trainer(targets, dtype):
    prefix = 3
    generator = torch.Generator().manual_seed(29)
    hidden = torch.randn((1, prefix + targets, 6), generator=generator, dtype=dtype,
                         requires_grad=True)
    weight = torch.randn((17, 6), generator=generator, dtype=dtype, requires_grad=True)
    row = {"input_ids": [index % 17 for index in range(prefix + targets)], "prefix": prefix}
    base = SimpleNamespace(
        config=SimpleNamespace(final_logit_softcapping=4.0),
        model=lambda **kwargs: SimpleNamespace(last_hidden_state=hidden),
        lm_head=SimpleNamespace(weight=weight),
    )
    cpu_torch = SimpleNamespace(
        tensor=lambda *args, **kwargs: torch.tensor(*args, **{**kwargs, "device": "cpu"}),
        nn=torch.nn, tanh=torch.tanh,
    )
    original = v2.trainer_loss(base, cpu_torch)(row)
    expected_grads = torch.autograd.grad(original, (hidden, weight))
    actual = chunked.loss_sum(base, row)
    actual_grads = torch.autograd.grad(actual, (hidden, weight))
    torch.testing.assert_close(actual, original, rtol=2e-6, atol=2e-4)
    tolerance = 0.025 if dtype == torch.bfloat16 else 1e-5
    for actual_grad, expected_grad in zip(actual_grads, expected_grads):
        torch.testing.assert_close(actual_grad, expected_grad, rtol=tolerance, atol=tolerance)
    with torch.no_grad():
        torch.testing.assert_close(chunked.loss_sum(base, row), original.detach(), rtol=2e-6, atol=2e-4)


def test_checkpoint_does_not_save_vocab_sized_activations():
    hidden = torch.randn(1, 1028, 6, requires_grad=True)
    weight = torch.randn(17, 6)
    row = {"input_ids": [index % 17 for index in range(1028)], "prefix": 3}
    base = SimpleNamespace(
        config=SimpleNamespace(final_logit_softcapping=4.0),
        model=lambda **kwargs: SimpleNamespace(last_hidden_state=hidden),
        lm_head=SimpleNamespace(weight=weight),
    )
    saved_shapes = []

    def save_tensor(tensor):
        saved_shapes.append(tuple(tensor.shape))
        return tensor

    with torch.autograd.graph.saved_tensors_hooks(save_tensor, lambda tensor: tensor):
        loss = chunked.loss_sum(base, row)
    assert not any(len(shape) >= 2 and shape[-1] == 17 and shape[-2] > 6 for shape in saved_shapes)
    loss.backward()
    assert torch.isfinite(hidden.grad).all()


def test_inspect_notebook_and_source_tampering(capsys):
    document = builder.build()
    state = {}
    for cell in document["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), cell["id"], "exec"), state)
    assert "12015 total / 4668 target tokens" in capsys.readouterr().out
    assert state["MODE"] == "inspect"
    state["SOURCES"] = copy.copy(state["SOURCES"])
    state["SOURCES"]["chunked_repair_loss_v1.py"] += "\n"
    with pytest.raises(ValueError, match="source hashes"):
        exec("".join(document["cells"][-1]["source"]), state)


@pytest.mark.parametrize(("rate", "balance", "approval"), [
    (None, 140, "run chunked length probe"),
    (2.1, 140, "run chunked length probe"),
    (1.9, 2, "run chunked length probe"),
    (1.9, 140, "run length probe"),
])
def test_invalid_inputs_fail_before_gpu(monkeypatch, tmp_path, rate, balance, approval):
    monkeypatch.setattr(probe, "physical_l4", lambda: pytest.fail("Touched GPU"))
    with pytest.raises(ValueError):
        probe.run(tmp_path, tmp_path, rate, balance, approval, False, 0)


def test_v3_receipt_and_existing_run_are_preserved(monkeypatch, tmp_path):
    parent = tmp_path / "gemma_fasteval" / "lora_runs"
    parent.mkdir(parents=True)
    monkeypatch.setattr(probe, "physical_l4", lambda: {"index": 0, "name": "NVIDIA L4"})
    monkeypatch.setattr(probe, "stage_environment_and_base",
                        lambda *args, **kwargs: (tmp_path / "python", tmp_path / "model"))

    def fake_child(command, deadline, env, log):
        assert command[2].endswith("colab_repair_length_probe_v3.py")
        (parent / probe.TAG / "probe_result.json").write_text(json.dumps({
            "status": "synthetic_forward_backward_passed", "full_tokens": probe.FULL_TOKENS,
            "prefix_tokens": probe.PREFIX_TOKENS,
            "target_tokens": probe.FULL_TOKENS - probe.PREFIX_TOKENS,
            "loss_version": chunked.LOSS_VERSION, "chunk_tokens": chunked.CHUNK_TOKENS,
            "optimizer_updates": 0,
        }))

    monkeypatch.setattr(probe, "visible", fake_child)
    args = (tmp_path, tmp_path, 2, 140, "run chunked length probe", False, time.monotonic())
    probe.run(*args)
    output = parent / probe.TAG
    assert json.loads((output / "outcome.json").read_text())["status"] == "synthetic_forward_backward_passed"
    with pytest.raises(FileExistsError):
        probe.run(*args)
