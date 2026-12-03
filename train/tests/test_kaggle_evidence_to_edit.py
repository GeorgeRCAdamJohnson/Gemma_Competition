import copy
import hashlib
import io
import json
from contextlib import redirect_stdout

import pytest

from train import build_evidence_to_edit_notebook as builder
from train import audit_task_specific_corpus as task_corpus
from train.audit_repair_training_format import FORMAT
from train import colab_evidence_to_edit_pilot as colab
from train import evidence_to_edit_pilot as pilot
from train import kaggle_evidence_to_edit as job
from train.tool_state_data import call, native_history, reply


SURFACE = {
    "system_message": {"role": "system", "content": "Fixture fixer"},
    "tools": [{"type": "function", "function": {
        "name": name, "parameters": {"type": "object", "properties": {"filepath": {"type": "string"}}},
    }} for name in ("read_file", "edit_file")],
}


class Tokenizer:
    def apply_chat_template(self, messages, *, add_generation_prompt, **kwargs):
        return [1, 2] if add_generation_prompt else [1, 2, 3, 4]


def example(index, split):
    observation = reply("read_file", {"content": "def label(): return ''"})
    return {
        "id": f"{split}-{index}", "family_id": f"{split}-{index}", "source_group": split,
        "split": split, "slice_tags": ["same_location"], "workspace_sha256": "a" * 64,
        "provenance": {"revision": "fixture", "license": "MIT", "observation_sha256s": [
            hashlib.sha256(observation["content"].encode()).hexdigest()]},
        "tools": copy.deepcopy(SURFACE["tools"]),
        "messages": native_history([
            SURFACE["system_message"], {"role": "user", "content": "Repair the label."},
            call("read_file", {"filepath": "module.py"}), observation,
            call("edit_file", {"filepath": "module.py"}),
        ]),
    }


def test_native_audit_and_seeded_family_order():
    rows = [example(i, s) for s, n in (("train", 80), ("validation", 20)) for i in range(n)]
    donor = copy.deepcopy(rows[0])
    donor["id"] = "train-second-example"
    rows.append(donor)
    approved, encoded, receipt = job.audit_rows(rows, SURFACE, Tokenizer())
    assert receipt["families"] == {"train": 80, "validation": 20}
    assert encoded["train-0"]["prefix"] == 2
    order = job.training_order(approved, 256)
    by_id = {row["id"]: row["family_id"] for row in rows}
    assert order == job.training_order(list(reversed(approved)), 256)
    assert len(order) == 256
    for offset in range(0, 256, 80):
        block = order[offset:offset + 80]
        assert len({by_id[row_id] for row_id in block}) == len(block)

    rows[80]["source_group"] = "train"
    with pytest.raises(ValueError, match="Source groups leak"):
        job.audit_rows(rows, SURFACE, Tokenizer())


def test_full_corpus_audit_uses_thinking_enabled_for_prefix_and_target():
    class ThinkingTokenizer(Tokenizer):
        def __init__(self):
            self.settings = []

        def apply_chat_template(self, messages, *, add_generation_prompt, **kwargs):
            self.settings.append(kwargs.get("enable_thinking"))
            return super().apply_chat_template(messages, add_generation_prompt=add_generation_prompt, **kwargs)

    tokenizer = ThinkingTokenizer()
    rows = [example(i, split) for split, count in (("train", 80), ("validation", 20)) for i in range(count)]
    approved, _, receipt = job.audit_rows(rows, SURFACE, tokenizer)
    assert tokenizer.settings == [True] * (2 * len(rows))
    tokenizer.settings.clear()
    job.packed_memory_lora.encode_training_rows(tokenizer, approved, job.CAP, receipt)
    assert tokenizer.settings == [True] * (2 * len(rows))
    tokenizer.settings.clear()
    job.packed_memory_lora.encode_training_rows(tokenizer, approved[:1], job.CAP, {})
    assert tokenizer.settings == [None, None]


def task_specific_fixture():
    surface = {
        "format": FORMAT, "enable_thinking": True,
        "instruction_template": "Fix {problem_description}\n{hints?}",
        "identity_instruction": "fixed identity", "tools": copy.deepcopy(SURFACE["tools"]),
    }
    rows = [example(i, split) for split, count in (("train", 80), ("validation", 20))
            for i in range(count)]
    for row in rows:
        row["task"] = {"problem_description": row["id"], "hints": ""}
        row["messages"][0]["content"] = f"Fix {row['id']}\n\n\nfixed identity"
    return rows, surface


def test_task_specific_corpus_requires_independent_splits_and_matching_tasks():
    rows, surface = task_specific_fixture()
    _, encoded, receipt = task_corpus.audit_rows(rows, surface, Tokenizer(), 18000)
    assert receipt["families"] == {"train": 80, "validation": 20}
    assert receipt["training_ready"] is False
    assert encoded["train-0"]["prefix"] == 2
    rows[80]["source_group"] = "train"
    with pytest.raises(ValueError, match="Source groups leak"):
        task_corpus.audit_rows(rows, surface, Tokenizer(), 18000)
    rows[80]["source_group"] = "validation"
    rows[0]["task"]["problem_description"] = "different task"
    with pytest.raises(ValueError, match="task-specific system instruction"):
        task_corpus.audit_rows(rows, surface, Tokenizer(), 18000)


def test_task_specific_corpus_enforces_family_and_completion_limits():
    rows, surface = task_specific_fixture()
    rows[1]["family_id"] = rows[0]["family_id"]
    with pytest.raises(ValueError, match="train requires 80 distinct family IDs"):
        task_corpus.audit_rows(rows, surface, Tokenizer(), 18000)
    rows[1]["family_id"] = rows[1]["id"]

    class LongCompletionTokenizer:
        def apply_chat_template(self, messages, *, add_generation_prompt, **kwargs):
            return [1, 2] if add_generation_prompt else [1, 2] + [3] * 5001

    with pytest.raises(ValueError, match="completion cap"):
        task_corpus.audit_rows(rows, surface, LongCompletionTokenizer(), 18000)
    rows[0]["split"] = "test"
    with pytest.raises(ValueError, match="only model-facing train/validation"):
        task_corpus.audit_rows(rows, surface, Tokenizer(), 18000)


@pytest.mark.parametrize(("field", "expected"), [
    ("target", "one native edit_file"),
    ("observation", "mismatched tool observation"),
    ("oracle", "only model-facing train/validation"),
])
def test_task_specific_corpus_rejects_untrusted_inputs(field, expected):
    rows, surface = task_specific_fixture()
    row = rows[0]
    if field == "target":
        row["messages"][-1]["tool_calls"][0]["function"]["name"] = "read_file"
    elif field == "observation":
        row["messages"][-2]["content"] = "changed"
    else:
        row["oracle"] = {}
    with pytest.raises(ValueError, match=expected):
        task_corpus.audit_rows([row], surface, Tokenizer(), 18000)


@pytest.mark.parametrize(("field", "value", "expected"), [
    ("split", "test", "only model-facing train/validation"),
    ("oracle", {}, "only model-facing train/validation"),
    ("target", "read_file", "one native edit_file"),
    ("observation", "fake output", "mismatched tool observation"),
])
def test_rejects_non_edit_targets_and_unapproved_inputs(field, value, expected):
    row = example(0, "train")
    if field == "target":
        row["messages"][-1]["tool_calls"][0]["function"]["name"] = value
    elif field == "observation":
        row["messages"][-2]["content"] = value
    else:
        row[field] = value
    with pytest.raises(ValueError, match=expected):
        job.audit_rows([row], SURFACE, Tokenizer())


def test_default_notebook_is_safe_and_frozen_modes_require_bound_registration(tmp_path):
    sources = builder.source_files()
    unconfigured = builder.notebook(sources)
    namespace = {}
    with redirect_stdout(io.StringIO()) as output:
        for cell in unconfigured["cells"]:
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), cell["id"], "exec"), namespace)
    assert "BLOCKED" in output.getvalue()
    with pytest.raises(ValueError, match="without registration"):
        builder.notebook(sources, mode="train")

    path = tmp_path / "registration.json"
    path.write_text(json.dumps({"mode": "train", "source_files": {}}))
    with pytest.raises(ValueError, match="does not bind"):
        builder.notebook(sources, mode="train", registration=path,
                         mounted_path="/kaggle/input/test-registration/registration.json")


def test_training_requires_parser_receipt_for_the_exact_pilot(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "MOUNT", tmp_path)
    pins = {k: "pin" for k in ("corpus_files", "base_files", "packages", "requirements_sha256", "source_files")}
    outcome = {**pins, "mode": "pilot", "status": "trained_requires_serving_probe", "steps": 3,
               "adapter_sha256": "adapter", "adapter_config_sha256": "config",
               "max_train_tokens": 4000, "non_update_seconds": 500, "max_update_seconds": 20,
               "elapsed_seconds": 560}
    gate = {"adapter_sha256": "adapter", "adapter_config_sha256": "config", "base_sha256": job.BASE_SHA,
            "vllm": "0.19.1", "native_parser": True, "adapter_effect": True, "correct_routing": True}
    reg = {**pins, "max_seconds": 7200}
    for name, value in (("pilot_receipt", outcome), ("pilot_serving_receipt", gate)):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(value))
        reg.update({name: str(path), f"{name}_sha256": job.digest(path)})
    job.verify_pilot(reg)
    gate["adapter_sha256"] = "different-adapter"
    path.write_text(json.dumps(gate))
    reg["pilot_serving_receipt_sha256"] = job.digest(path)
    with pytest.raises(ValueError, match="exact adapter"):
        job.verify_pilot(reg)


def test_seed_lora_uses_original_native_edit_targets_and_never_grades_on_train_family():
    rows = pilot.pilot_rows()
    assert job.validate_native_rows(rows) == {"train": 4, "validation": 1}
    for row in rows:
        target = row["messages"][-1]["tool_calls"][0]["function"]
        assert target["name"] == "edit_file"
        assert set(target["arguments"]) == {"filepath", "old_string", "new_string"}
        history = row["messages"][-2]["content"]
        assert "issue_contract" not in history


def test_seed_cpu_check_never_inspects_gpu(tmp_path, monkeypatch):
    wheel = tmp_path / pilot.EDIT_WHEEL
    wheel.write_bytes(b"fixture")
    receipt = {"edit_core_sha256": job.digest(wheel), "families": [{}]}
    monkeypatch.setattr(pilot, "replay", lambda _wheelhouse: receipt)
    monkeypatch.setattr(pilot, "physical_l4", lambda: pytest.fail("CPU check inspected GPU"))
    pilot.run_pilot({"fixture_replay": receipt}, tmp_path, mode="cpu_check", fixture_wheelhouse=tmp_path)
    wheel.write_bytes(b"changed")
    with pytest.raises(ValueError, match="wheel checksum"):
        pilot.run_pilot({"fixture_replay": receipt}, tmp_path, mode="cpu_check", fixture_wheelhouse=tmp_path)


@pytest.mark.parametrize("rate", [None, float("nan"), 0, 2.01])
def test_colab_rejects_missing_or_over_budget_rate_before_touching_drive(rate, tmp_path):
    with pytest.raises(ValueError, match="current visible Colab L4 rate"):
        colab.run_colab({}, tmp_path, tmp_path, rate, 0)


@pytest.mark.parametrize("tag", ["../existing", "nested/run", r"C:\existing", ""])
def test_colab_rejects_unsafe_run_tag_before_hardware_probe(tag, tmp_path, monkeypatch):
    monkeypatch.setattr(colab, "physical_l4", lambda: pytest.fail("Unsafe tag reached GPU probe"))
    with pytest.raises(ValueError, match="path-safe"):
        colab.run_colab({"run_tag": tag}, tmp_path, tmp_path, 1.94, 0)
def test_frozen_colab_development_notebook_inspects_exact_corpus(capsys):
    import base64

    from train.build_colab_repair_decisions import DATA, ROOT
    from train.colab_repair_decisions import load_corpus, pilot_draws
    from train.kaggle_evidence_to_edit import digest

    nb = json.loads((ROOT / "colab_repair_decisions_v1_visible.ipynb").read_bytes())
    state = {}
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), cell["id"], "exec"), state)
    output = capsys.readouterr().out.splitlines()
    assert output[:2] == [
        "SETTINGS_OK: mode=inspect. Continue to the final cell (or Run All).",
        "NOTEBOOK_START: checking frozen inputs (mode=inspect)",
    ]
    assert output[2].startswith("CORPUS_OK ")
    assert json.loads(output[2].removeprefix("CORPUS_OK "))["family_counts"] == {"train": 24, "validation": 8}
    supplied = DATA / "repair-train-validation-v1.zip"
    assert supplied.read_bytes() == base64.b64decode(state["CORPUS"])
    registration = json.loads(state["REGISTRATION_BYTES"])
    assert (DATA / "registration.json").read_bytes() == state["REGISTRATION_BYTES"]
    assert digest(DATA / "replay-audit-v1.zip") == registration["replay_audit_zip_sha256"]
    rows, audit = load_corpus(supplied.read_bytes(), registration["corpus_sha256"])
    train_ids = {row["id"] for row in rows if row["split"] == "train"}
    draws = pilot_draws(rows, audit["masked_prefix_total_tokens_by_id"])
    assert len(set(draws)) == len(draws) == 12
    assert set(draws) <= train_ids


def test_visible_colab_reports_stderr_and_fails_on_bad_corpus(tmp_path, capsys):
    import subprocess

    from train.build_colab_repair_decisions import DATA, build

    nb, _ = build(DATA / "repair-train-validation-v1.zip", DATA / "replay-audit-v1.zip")
    invalid = tmp_path / "invalid.zip"
    invalid.write_bytes(b"not the registered data")
    _, settings, payload, run = nb["cells"]
    state = {}
    for cell in (settings, payload):
        exec("".join(cell["source"]), state)
    state["DATASET_PATH"] = invalid
    with pytest.raises(subprocess.CalledProcessError):
        exec("".join(run["source"]), state)
    text = capsys.readouterr().out
    assert "Corpus archive SHA256 differs from the frozen registration" in text
    assert "CORPUS_OK" not in text


def test_colab_development_notebook_rejects_bad_launch_and_oracles():
    from train.build_colab_repair_decisions import DATA
    from train.colab_repair_decisions import launch_checks, load_corpus
    from train.kaggle_evidence_to_edit import digest

    oracle = DATA / "replay-audit-v1.zip"
    with pytest.raises(ValueError, match="Only a train/validation archive"):
        load_corpus(oracle.read_bytes(), digest(oracle))
    with pytest.raises(ValueError, match="balance"):
        launch_checks(1.94, 1, "run development pilot")
    with pytest.raises(ValueError, match="APPROVAL"):
        launch_checks(1.94, 4, "")
