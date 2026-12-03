import copy
from types import SimpleNamespace

import pytest
import torch
import torch.nn.functional as F

from train import chunked_repair_loss_v1 as chunked
from train import long_context_repair_engine_v1 as engine
from train.tests.test_kaggle_evidence_to_edit import Tokenizer, task_specific_fixture


def make_base():
    generator = torch.Generator(device="cpu").manual_seed(7)
    hidden = torch.randn(19, 6, generator=generator, requires_grad=True)
    head = torch.randn(19, 6, generator=generator)
    return SimpleNamespace(
        config=SimpleNamespace(final_logit_softcapping=4.0),
        model=lambda input_ids, **kwargs: SimpleNamespace(last_hidden_state=hidden[input_ids]),
        lm_head=SimpleNamespace(weight=head),
    ), hidden


def full_loss(base, row):
    ids = torch.tensor([row["input_ids"]], device="cpu")
    hidden = base.model(input_ids=ids).last_hidden_state
    logits = F.linear(hidden[:, row["prefix"] - 1:-1], base.lm_head.weight)
    logits = 4.0 * torch.tanh(logits.float() / 4.0)
    return F.cross_entropy(logits.flatten(0, 1), ids[:, row["prefix"]:].flatten(), reduction="sum")


def rows(split):
    return [
        {"split": split, "prefix": 2, "input_ids": [1, 2, 3, 4]},
        {"split": split, "prefix": 3, "input_ids": [i % 19 for i in range(517)]},
    ]


def test_training_window_uses_chunked_loss_and_weights_all_target_tokens(monkeypatch):
    base, parameter = make_base()
    window = rows("train")
    tokens = 2 + 514
    expected = sum(full_loss(base, row) for row in window) / tokens
    expected_grad = torch.autograd.grad(expected, parameter)[0]
    original = chunked.loss_sum
    calls = []

    def observe(model, row):
        calls.append(row)
        return original(model, row)

    monkeypatch.setattr(chunked, "loss_sum", observe)
    actual, actual_tokens = engine.backward_training_window(base, window)
    assert calls == window
    assert actual_tokens == tokens
    assert actual == pytest.approx(float(expected.detach()), rel=1e-6)
    torch.testing.assert_close(parameter.grad, expected_grad, rtol=1e-5, atol=1e-6)


def test_validation_is_weighted_and_never_records_gradients(monkeypatch):
    base, parameter = make_base()
    validation = rows("validation")
    expected = sum(full_loss(base, row) for row in validation) / 516
    original = chunked.loss_sum
    calls = []

    def observe(model, row):
        calls.append(torch.is_grad_enabled())
        return original(model, row)

    monkeypatch.setattr(chunked, "loss_sum", observe)
    actual, tokens = engine.validation_nll(base, validation)
    assert calls == [False, False]
    assert tokens == 516
    assert actual == pytest.approx(float(expected.detach()), rel=1e-6)
    assert parameter.grad is None


def test_invalid_window_fails_before_backward():
    base, parameter = make_base()
    window = rows("train")
    window[1]["prefix"] = len(window[1]["input_ids"])
    with pytest.raises(ValueError, match="boundary"):
        engine.backward_training_window(base, window)
    assert parameter.grad is None
    with pytest.raises(ValueError, match="validation"):
        engine.validation_nll(base, rows("train"))
    with pytest.raises(RuntimeError, match="gradients enabled"):
        with torch.no_grad():
            engine.backward_training_window(base, rows("train"))


def test_task_specific_audit_remains_structural_and_fail_closed():
    data, surface = task_specific_fixture()
    _, encoded, receipt = engine.audit_development_rows(data, surface, Tokenizer(), 12025)
    assert receipt["training_ready"] is False
    assert receipt["status"] == "task_specific_structural_audit_only"
    assert receipt["sequence_cap"] == 12025
    assert receipt["max_target_tokens"] == 2
    assert receipt["loss_version"] == chunked.LOSS_VERSION
    assert encoded["train-0"]["prefix"] == 2

    changed = copy.deepcopy(data)
    changed[0]["task"]["problem_description"] = "different task"
    with pytest.raises(ValueError, match="task-specific system instruction"):
        engine.audit_development_rows(changed, surface, Tokenizer(), 12025)
    changed = copy.deepcopy(data)
    changed[80]["source_group"] = "train"
    with pytest.raises(ValueError, match="Source groups leak"):
        engine.audit_development_rows(changed, surface, Tokenizer(), 12025)


def test_task_specific_audit_retains_full_candidate_without_raising_caps():
    class LongTokenizer:
        def __init__(self, full, prefix):
            self.full = [1] * full
            self.prefix = prefix

        def apply_chat_template(self, messages, *, add_generation_prompt, **kwargs):
            return self.full[:self.prefix] if add_generation_prompt else self.full

    data, surface = task_specific_fixture()
    _, encoded, receipt = engine.audit_development_rows(data, surface, LongTokenizer(12025, 7357), 12025)
    assert len(encoded["train-0"]["input_ids"]) == 12025
    assert receipt["max_target_tokens"] == 4668
    assert receipt["training_ready"] is False
    with pytest.raises(ValueError, match="oversized"):
        engine.audit_development_rows(data, surface, LongTokenizer(12026, 7358), 12025)
    with pytest.raises(ValueError, match="completion cap"):
        engine.audit_development_rows(data, surface, LongTokenizer(12025, 7024), 12025)
