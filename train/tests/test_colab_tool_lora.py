import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from train.colab_tool_lora import sha, verify_files
from train.packed_lora_checks import compare_logits, reference_inputs, require_equivalence, require_fidelity
from train.tool_state_cases import expanded_cases


class ColabToolLoraTests(unittest.TestCase):
    def test_notebook_preflight_accepts_empty_rejections_and_rejects_modified_inputs(self):
        notebook = Path(__file__).resolve().parents[1] / "colab_tool_lora_ide.ipynb"
        source = "".join(json.loads(notebook.read_text(encoding="utf-8"))["cells"][4]["source"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "input" / "data"
            data.mkdir(parents=True)
            (data / "data.jsonl").write_text("fixture", encoding="utf-8")
            dataset_hash = sha(data / "data.jsonl")
            manifest = {
                "dataset_sha256": dataset_hash, "training_ready": False,
                "counts": {"train": 2048, "validation": 512, "test": 512},
            }
            audit = {
                "dataset_sha256": dataset_hash, "transformers_version": "5.13.1",
                "accepted": 3072, "rejected": [], "max_length": 2048,
            }
            (data / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (data / "tokenization_receipt.json").write_text(json.dumps(audit), encoding="utf-8")
            files = {f"data/{path.name}": sha(path) for path in data.iterdir()}
            bundle = root / "bundle.tar"
            with tarfile.open(bundle, "w") as archive:
                for path in data.iterdir():
                    archive.add(path, arcname=f"data/{path.name}")
            staging = root / "staging"
            scope = {
                "Path": lambda value: staging if value == "/content/tool_lora_20261117_p5" else Path(value),
                "json": json, "tarfile": tarfile, "BUNDLE_PATH": bundle,
                "EMBEDDED_RUN": {"files": files}, "REGISTRATION": {"files": dict(files)},
                "sha256_file": sha,
            }
            exec(source, scope)
            exec(source, scope)
            receipt = staging / "data" / "tokenization_receipt.json"
            audit["rejected"] = [{"id": "bad-row"}]
            receipt.write_text(json.dumps(audit), encoding="utf-8")
            files["data/tokenization_receipt.json"] = sha(receipt)
            with self.assertRaisesRegex(ValueError, "dataset/tokenizer receipt"):
                exec(source, scope)
            (staging / "data" / "data.jsonl").write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                exec(source, scope)

    def test_notebook_foreground_deadline_stops_a_silent_child(self):
        import sys
        import time

        notebook = Path(__file__).resolve().parents[1] / "colab_tool_lora_ide.ipynb"
        source = "".join(json.loads(notebook.read_text(encoding="utf-8"))["cells"][2]["source"])
        scope = {"subprocess": subprocess, "time": time, "START_EPOCH": time.time()}
        exec(source, scope)
        scope["START_EPOCH"] = time.time() - scope["EFFECTIVE_MAX_SECONDS"] + 120.25
        started = time.monotonic()
        with self.assertRaisesRegex(TimeoutError, "wall-clock deadline"):
            scope["run_visible"]([sys.executable, "-c", "import time; time.sleep(20)"])
        self.assertLess(time.monotonic() - started, 5)

    def test_reference_prompt_lengths_are_checked_before_model_load(self):
        import torch

        class ShortTokenizer:
            def __call__(self, prompt, return_tensors):
                return {"input_ids": torch.zeros((1, 13), dtype=torch.long)}

        with self.assertRaisesRegex(ValueError, "prompt 0.*13"):
            reference_inputs(ShortTokenizer())

    def test_expanded_programs_fail_before_and_pass_after_with_disjoint_families(self):
        families = {}
        signatures = set()
        cases = list(expanded_cases(32))
        self.assertEqual(len(cases) * 8, 3072)
        for case in cases:
            family = case["family_id"]
            self.assertEqual(families.setdefault(family, case["split"]), case["split"])
            signature = (case["before"], case["old"], case["new"], case["oracle"])
            self.assertNotIn(signature, signatures)
            signatures.add(signature)
            self.assertEqual(case["before"].count(case["old"]), 1)
            self.assertNotIn(case["new"], case["before"], case["case_id"])
            with self.assertRaises(AssertionError, msg=case["case_id"]):
                exec(case["before"] + "\n" + case["oracle"], {})
            after = case["before"].replace(case["old"], case["new"], 1)
            exec(after + "\n" + case["oracle"], {})

    def test_uploaded_source_hashes_are_enforced(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "script.py"
            path.write_text("original")
            config = {"files": {"script.py": sha(path)}}
            verify_files(root, config)
            path.write_text("changed")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verify_files(root, config)

    def test_logits_gates_enforce_thresholds_and_write_failure_receipts(self):
        import torch

        logits = [torch.tensor([[[1.0, 0.0], [0.0, 1.0]]])]
        different = [torch.tensor([[[0.0, 1.0], [1.0, 0.0]]])]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertTrue(require_fidelity(logits, logits, root)["passed"])
            with self.assertRaisesRegex(RuntimeError, "fidelity"):
                require_fidelity(logits, different, root)
            self.assertFalse(json.loads((root / "fidelity.json").read_text())["passed"])
            with self.assertRaisesRegex(RuntimeError, "equivalence"):
                require_equivalence(logits, different, root, "reload.json")
            with self.assertRaisesRegex(ValueError, "nonfinite"):
                compare_logits(logits, [torch.full((1, 2, 2), float("nan"))])


FAKE_CLI = r"""#!/usr/bin/env bash
set -eu
echo "$*" >> "$HOME/calls"
case "$1" in
usage)
    if [[ -f "$HOME/active" ]]; then assignments=1; else assignments=0; fi
    rate=1.94
    if [[ "$assignments" == 1 && "$SCENARIO" == expensive ]]; then rate=3.0; fi
    printf 'Current balance: 276.82 compute units\nUsage rate: %s/hr\nActive assignments: %s\n' "$rate" "$assignments"
    ;;
new) touch "$HOME/active" ;;
stop) rm "$HOME/active" ;;
exec)
    if [[ "${*: -1}" == *status.py ]]; then
        if [[ "$SCENARIO" == network ]]; then echo "LORA_TERMINAL_STATUS partial"; exit 1; fi
        if [[ "$SCENARIO" == failed ]]; then state=failed; else state=engineering_complete; fi
        printf 'LORA_TERMINAL_STATUS {"state": "%s"}\n' "$state"
    fi
    ;;
download) touch "${*: -1}" ;;
drivemount|upload) ;;
*) exit 2 ;;
esac
"""


@unittest.skipUnless(os.name == "posix", "Visible launcher requires Linux/WSL")
class ColabLauncherTests(unittest.TestCase):
    def run_launcher(self, scenario, *, max_seconds=7200, max_cu=4.0):
        import hashlib

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, content in (("colabw", FAKE_CLI), ("sleep", "#!/bin/sh\nexit 0\n")):
                path = root / name
                path.write_text(content)
                path.chmod(0o755)
            package = root / "package"
            package.mkdir()
            for name in ("bundle.tar", "stage.py", "status.py"):
                (package / name).write_bytes(b"fixture")
            (package / "registration.json").write_text(json.dumps({
                "session": "e4b-tool-lora-20261117-p2", "max_seconds": max_seconds, "max_cu": max_cu,
                "remote_root": "/content/tool_lora_20261117_p2",
                "bundle_sha256": hashlib.sha256(b"fixture").hexdigest(),
            }))
            launcher = Path(__file__).resolve().parents[2] / "colab_fasteval" / "colab_tool_lora.sh"
            environment = dict(os.environ, HOME=str(root), SCENARIO=scenario,
                               PATH=str(root) + os.pathsep + os.environ["PATH"])
            result = subprocess.run(["bash", str(launcher), str(package)], env=environment,
                                    capture_output=True, text=True, timeout=15)
            return result, (root / "calls").read_text().splitlines()

    def test_completion_collects_then_stops(self):
        result, calls = self.run_launcher("complete")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(call.startswith("new ") for call in calls), 1)
        self.assertEqual(sum(call.startswith("stop ") for call in calls), 1)
        self.assertTrue(any(call.startswith("download ") for call in calls))

    def test_smaller_remaining_budget_sets_dynamic_balance_floor(self):
        result, calls = self.run_launcher("complete", max_seconds=5400, max_cu=3.0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("maximum5400s or3.0CU; stop balance 273.82 CU", result.stdout)
        self.assertEqual(sum(call.startswith("new ") for call in calls), 1)

    def test_failed_receipt_is_not_success(self):
        result, calls = self.run_launcher("failed")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(call.startswith("download ") for call in calls))
        self.assertEqual(sum(call.startswith("stop ") for call in calls), 1)

    def test_high_rate_stops_before_consent(self):
        result, calls = self.run_launcher("expensive")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(call.startswith("drivemount ") for call in calls))
        self.assertEqual(sum(call.startswith("stop ") for call in calls), 1)

    def test_network_failure_does_not_accept_partial_success(self):
        result, calls = self.run_launcher("network")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(call.startswith("download ") for call in calls))
        self.assertEqual(sum(call.startswith("stop ") for call in calls), 1)


if __name__ == "__main__":
    unittest.main()
