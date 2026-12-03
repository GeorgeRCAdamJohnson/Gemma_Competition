import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
import torch.nn as nn

from train.packed_memory_lora import (backward_window, encode, examples, load_rows,
                                     lora_target_modules, save_training_checkpoint, source_name,
                                     training_windows)
from train.tool_state_data import call, native_history, reply, validate_rows


class Template:
    def __init__(self, full):
        self.full = full
        self.offered_tools = []

    def apply_chat_template(self, messages, **options):
        if options.get("return_dict", True):
            return {"input_ids": self.full, "attention_mask": [1] * len(self.full)}
        self.offered_tools.append(options["tools"])
        return [1, 2] if options["add_generation_prompt"] else self.full


def rows():
    result = []
    for split in ("train", "validation", "test"):
        result.append({
            "id": split, "family_id": split, "split": split, "role": "fixer",
            "tools": [{"type": "function", "function": {
                "name": "read_file", "parameters": {
                    "type": "object", "properties": {"filepath": {"type": "string"}},
                    "required": ["filepath"],
                },
            }}],
            "messages": native_history([
                {"role": "user", "content": "Inspect current source."},
                call("read_file", {"filepath": "module.py"}),
                reply("read_file", {"status": "ok", "content": "pass"}),
                call("read_file", {"filepath": "other.py"}),
            ]),
        })
    return result


class PackedMemoryDataTests(unittest.TestCase):
    def test_lora_target_coverage_accounts_for_shared_kv_layers_without_value_projections(self):
        class Attention(nn.Module):
            def __init__(self, value_projection):
                super().__init__()
                self.q_proj = nn.Linear(2, 2)
                if value_projection:
                    self.v_proj = nn.Linear(2, 2)

        class Layer(nn.Module):
            def __init__(self, value_projection):
                super().__init__()
                self.self_attn = Attention(value_projection)

        class TextModel(nn.Module):
            def __init__(self):
                super().__init__()
                self.config = SimpleNamespace(num_hidden_layers=3, num_kv_shared_layers=2)
                self.model = nn.Module()
                self.model.layers = nn.ModuleList([Layer(True), Layer(False), Layer(False)])

        targets = lora_target_modules(TextModel())
        self.assertEqual(len(targets), 4)
        self.assertEqual(sum(name.endswith(".q_proj") for name in targets), 3)
        self.assertEqual(sum(name.endswith(".v_proj") for name in targets), 1)

    def test_intermediate_checkpoint_is_persisted_with_hash_and_never_overwritten(self):
        class FakeModel:
            def save_pretrained(self, path, safe_serialization):
                self.assert_safe = safe_serialization
                (path / "adapter_model.safetensors").write_bytes(b"fixture adapter")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = FakeModel()
            save_training_checkpoint(model, root, 4)
            receipt = json.loads((root / "step_000004" / "checkpoint_receipt.json").read_text())
            self.assertTrue(model.assert_safe)
            self.assertEqual(receipt["adapter_sha256"], hashlib.sha256(b"fixture adapter").hexdigest())
            self.assertFalse(receipt["serving_validated"])
            with self.assertRaises(FileExistsError):
                save_training_checkpoint(model, root, 4)

    def test_shared_kv_target_count_mismatch_fails_with_expected_and_actual_counts(self):
        class BadModel(nn.Module):
            def __init__(self):
                super().__init__()
                self.config = SimpleNamespace(num_hidden_layers=3, num_kv_shared_layers=2)
                self.model = nn.Module()
                self.model.layers = nn.ModuleList([nn.Module(), nn.Module(), nn.Module()])

        with self.assertRaisesRegex(ValueError, "expected=.*actual="):
            lora_target_modules(BadModel())
    def test_mask_boundary_excludes_entire_prompt_without_dropping_target(self):
        row = examples()[0]
        result = encode(Template([1, 2, 9, 10]), row, 4)
        self.assertEqual(result["input_ids"][result["prefix"]:], [9, 10])
        for invalid in ([1, 3, 9], [1, 2], [1, 2, 9, 10, 11]):
            with self.subTest(full=invalid), self.assertRaisesRegex(ValueError, "Unstable or oversized"):
                encode(Template(invalid), row, 4)

    def test_checkpoint_mapping_excludes_nontext_parameters(self):
        self.assertEqual(
            source_name("model.layers.0.self_attn.q_proj.weight"),
            "model.language_model.layers.0.self_attn.q_proj.weight",
        )
        with self.assertRaisesRegex(ValueError, "Unexpected text parameter"):
            source_name("vision_tower.weight")

    def test_native_target_uses_per_row_tools_for_both_template_calls(self):
        row = rows()[0]
        tokenizer = Template([1, 2, 9])
        encode(tokenizer, row, 3)
        self.assertEqual(tokenizer.offered_tools, [row["tools"], row["tools"]])

    def test_family_leak_and_mismatched_response_are_rejected(self):
        data = rows()
        validate_rows(data)
        invalid = copy.deepcopy(data)
        invalid[1]["family_id"] = invalid[0]["family_id"]
        with self.assertRaisesRegex(ValueError, "leaks"):
            validate_rows(invalid)
        invalid = copy.deepcopy(data)
        invalid[0]["messages"][2]["tool_call_id"] = "not_the_call"
        with self.assertRaisesRegex(ValueError, "mismatched"):
            validate_rows(invalid)

    def test_bad_arguments_and_fixer_submission_are_rejected(self):
        data = rows()
        data[0]["messages"][-1]["tool_calls"][0]["function"]["arguments"]["made_up"] = True
        with self.assertRaisesRegex(ValueError, "Unknown native"):
            validate_rows(data)
        data = rows()
        data[0]["tools"].append({"type": "function", "function": {
            "name": "submit_patch", "parameters": {"type": "object", "properties": {}},
        }})
        data[0]["messages"][-1] = call("submit_patch", {})
        with self.assertRaisesRegex(ValueError, "Fixer cannot submit"):
            validate_rows(data)

    def test_native_call_ids_are_unique_and_responses_stay_linked(self):
        data = rows()
        messages = data[0]["messages"]
        self.assertEqual(messages[1]["tool_calls"][0]["id"], messages[2]["tool_call_id"])
        self.assertNotEqual(messages[1]["tool_calls"][0]["id"], messages[-1]["tool_calls"][0]["id"])
        messages[-1]["tool_calls"][0]["id"] = messages[1]["tool_calls"][0]["id"]
        with self.assertRaisesRegex(ValueError, "duplicate native call ID"):
            validate_rows(data)

    def test_manifest_integrity_and_engineering_gate_precede_dataset_use(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / "data.jsonl"
            raw = "".join(json.dumps(row) + "\n" for row in rows()).encode()
            path.write_bytes(raw)
            (directory / "manifest.json").write_text(json.dumps({
                "dataset_sha256": hashlib.sha256(raw).hexdigest(), "training_ready": False,
            }))
            with self.assertRaisesRegex(ValueError, "not training-ready"):
                load_rows(path)
            data, receipt = load_rows(path, engineering_pilot=True)
            self.assertEqual(len(data), 3)
            self.assertTrue(receipt["engineering_pilot"])
            data, receipt = load_rows(path, exploratory_data=True)
            self.assertTrue(receipt["exploratory_data"])
            self.assertFalse(receipt["manifest"]["training_ready"])
            with self.assertRaisesRegex(ValueError, "Choose either"):
                load_rows(path, engineering_pilot=True, exploratory_data=True)
            with self.assertRaisesRegex(ValueError, "requires an explicit dataset"):
                load_rows(None, exploratory_data=True)
            path.write_bytes(raw + b"\n")
            with self.assertRaisesRegex(ValueError, "differs from manifest"):
                load_rows(path, engineering_pilot=True)

    def test_accumulation_weights_by_all_assistant_tokens_and_keeps_final_partial_window(self):
        data = [
            {"input_ids": list(range(5)), "prefix": 3},
            {"input_ids": list(range(10)), "prefix": 4},
            {"input_ids": list(range(4)), "prefix": 1},
        ]
        windows = list(training_windows(data, steps=2, accumulate=2))
        self.assertEqual([tokens for _, tokens in windows], [8, 3])
        self.assertEqual([len(window) for window, _ in windows], [2, 1])
        with self.assertRaisesRegex(ValueError, "one pass"):
            list(training_windows(data, steps=3, accumulate=2))
        with self.assertRaisesRegex(ValueError, "positive"):
            list(training_windows(data, steps=1, accumulate=0))

    def test_original_p1_data_path_is_unchanged(self):
        data, _ = load_rows(None)
        self.assertEqual(data, examples())
        self.assertEqual(sum(row["split"] == "train" for row in data), 20)
        self.assertEqual(sum(row["split"] == "validation" for row in data), 4)

    def test_accumulated_gradient_is_token_weighted_not_mean_of_example_means(self):
        import torch

        parameter = torch.tensor(1.0, requires_grad=True, device="cpu")
        window = [{"coefficient": 2.0}, {"coefficient": 12.0}]
        value = backward_window(window, 8, lambda row: parameter * row["coefficient"])
        self.assertAlmostEqual(value, 1.75)
        assert parameter.grad is not None
        self.assertAlmostEqual(float(parameter.grad), 1.75)
        parameter.grad = None
        with self.assertRaisesRegex(RuntimeError, "Nonfinite"):
            backward_window([{}], 1, lambda row: parameter * float("inf"))
        self.assertIsNone(parameter.grad)


if __name__ == "__main__":
    unittest.main()
