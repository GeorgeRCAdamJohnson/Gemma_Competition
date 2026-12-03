import base64
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

from kaggle_pkg import run_experiment as runner


def save(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


class ExperimentLauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.package = self.root / "source"
        self.package.mkdir()
        self.output = self.root / "run"
        self.log = self.root / "log.md"
        self.metadata = {
            "id": "owner/private-experiment", "code_file": "experiment.ipynb",
            "is_private": True, "kernel_type": "notebook", "language": "python",
        }
        self.notebook = {"cells": [{"cell_type": "code", "source": ["print('fixture')\n"]}]}
        self.registration = {
            "slug": self.metadata["id"], "comparison": "adapter on versus off",
            "criteria": {"net_extra_solves": 3}, "notebook_seconds": 3600,
        }
        self.save_package()
        self.backend = Mock(spec=runner.KaggleBackend)
        self.backend.source.side_effect = lambda slug, version=None: SimpleNamespace(
            metadata=SimpleNamespace(current_version_number=9, is_private=True),
            blob=SimpleNamespace(source=json.dumps(self.notebook)),
        )
        self.backend.status.return_value = ("COMPLETE", "")
        self.backend.push.return_value = 10

    def save_package(self):
        save(self.package / "experiment.ipynb", self.notebook)
        self.registration["notebook_sha256"] = runner.digest(
            (self.package / "experiment.ipynb").read_bytes()
        )
        save(self.package / "kernel-metadata.json", self.metadata)
        save(self.package / "registration.json", self.registration)

    def launch(self):
        return runner.launch(self.backend, self.package, self.output, 10, "NvidiaL4", self.log)

    def test_preflight_rejects_hash_privacy_and_syntax_changes(self):
        (self.package / "experiment.ipynb").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Notebook hash"):
            runner.preflight(self.package)
        self.metadata["is_private"] = False
        self.save_package()
        with self.assertRaisesRegex(ValueError, "private"):
            runner.preflight(self.package)
        self.metadata["is_private"] = True
        self.notebook["cells"][0]["source"] = ["def broken("]
        self.save_package()
        with self.assertRaises(SyntaxError):
            runner.preflight(self.package)

    def test_inspect_only_package_validates_offline_but_cannot_launch(self):
        self.registration["inspect_only"] = True
        self.save_package()
        runner.preflight(self.package)
        with self.assertRaisesRegex(ValueError, "inspect-only"):
            self.launch()
        self.assertEqual(self.backend.mock_calls, [])
        self.assertFalse(self.output.exists())

    def test_preflight_checks_embedded_bundle_not_only_notebook_hash(self):
        files = {
            "tasks.jsonl": b'{"instance_id":"fixture"}\n',
            "ab_tasks.json": b'["fixture"]',
            "arms/control/agent.py": b"pass\n",
        }
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            for name, data in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        bundle = buffer.getvalue()
        self.notebook["cells"][0]["source"] = [
            f"import base64\nbundle = base64.b64decode({base64.b64encode(bundle).decode()!r})\n"
        ]
        self.registration.update(
            bundle_sha256=runner.digest(bundle), tasks_sha256=runner.digest(files["tasks.jsonl"]),
            task_ids=["fixture"], arm_hashes={"control": runner.digest(json.dumps({
                "agent.py": runner.digest(files["arms/control/agent.py"]),
            }, sort_keys=True).encode())},
        )
        self.save_package()
        runner.preflight(self.package)
        self.registration["arm_hashes"]["control"] = "0" * 64
        self.save_package()
        with self.assertRaisesRegex(ValueError, "arm differs"):
            runner.preflight(self.package)

    def test_preregistration_and_immutable_snapshot_precede_only_push(self):
        def push(package, seconds, accelerator):
            self.assertIn("adapter on versus off", self.log.read_text())
            receipt = runner.read_json(self.output / "receipt.json")
            self.assertEqual(receipt["phase"], "push_attempted_do_not_retry")
            self.assertEqual(package, self.output / "package")
            self.assertEqual((seconds, accelerator), (3600, "NvidiaL4"))
            return 10
        self.backend.push.side_effect = push
        state = self.launch()
        self.assertEqual(state["version"], 10)
        self.backend.push.assert_called_once()
        self.assertEqual((self.output / "package" / "experiment.ipynb").read_bytes(),
                         (self.package / "experiment.ipynb").read_bytes())

    def test_new_kernel_uses_owned_listing_and_one_version_one_push(self):
        self.backend.owned_kernel_exists.return_value = False
        self.backend.push.return_value = 1
        state = runner.launch(self.backend, self.package, self.output, 1, "NvidiaL4", self.log)
        self.assertEqual(state["version"], 1)
        self.backend.source.assert_not_called()
        self.backend.status.assert_not_called()
        self.backend.push.assert_called_once()
        self.assertIn("expected version 1", self.log.read_text())

    def test_first_version_cannot_replace_an_existing_owned_kernel(self):
        self.backend.owned_kernel_exists.return_value = True
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            runner.launch(self.backend, self.package, self.output, 1, "NvidiaL4", self.log)
        self.backend.push.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_ambiguous_push_is_not_retried_and_existing_output_blocks_relaunch(self):
        self.backend.push.side_effect = requests.ConnectionError("lost response")
        with self.assertRaises(requests.ConnectionError):
            self.launch()
        self.backend.push.assert_called_once()
        state = runner.read_json(self.output / "receipt.json")
        self.assertIsNone(state["version"])
        self.assertEqual(state["phase"], "push_attempted_do_not_retry")
        with self.assertRaises(FileExistsError):
            self.launch()
        self.backend.push.assert_called_once()

    def test_wrong_version_or_active_previous_run_blocks_push(self):
        with self.assertRaisesRegex(RuntimeError, "previous version"):
            runner.launch(self.backend, self.package, self.output, 11, "NvidiaL4", self.log)
        self.backend.status.return_value = ("RUNNING", "")
        with self.assertRaisesRegex(RuntimeError, "no new launch"):
            self.launch()
        self.backend.push.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_source_package_mutation_during_remote_preflight_blocks_push(self):
        def source(slug, version=None):
            self.metadata["enable_internet"] = True
            save(self.package / "kernel-metadata.json", self.metadata)
            return SimpleNamespace(metadata=SimpleNamespace(current_version_number=9))
        self.backend.source.side_effect = source
        with self.assertRaisesRegex(ValueError, "changed during preflight"):
            self.launch()
        self.backend.push.assert_not_called()
        self.assertFalse(self.log.exists())

    def test_remote_source_mismatch_fails_before_monitor_or_download(self):
        state = self.launch()
        self.notebook["cells"][0]["source"] = ["print('different')"]
        with self.assertRaisesRegex(RuntimeError, "privacy/source mismatch"):
            runner.monitor(self.backend, state, self.output, 10, 1)
        self.backend.page.assert_not_called()
        self.backend.push.assert_called_once()

    def test_version_pinned_paginated_collection_preserves_incomplete_denominators(self):
        state = self.launch()
        partial = {
            "complete": False,
            "arms": {"M": {"expected": 104, "graded": 45, "resolved_among_graded": 17,
                           "not_started_deadline": 52, "evaluation_deadline": 7}},
        }
        self.backend.page.side_effect = [
            SimpleNamespace(log="actual log", files=[
                SimpleNamespace(file_name="memory_summary.json", url="summary"),
                SimpleNamespace(file_name="huge_weights.safetensors", url="skip"),
            ], next_page_token="page2"),
            SimpleNamespace(log="", files=[
                SimpleNamespace(file_name="runs/traces/trace_fixture.json", url="trace"),
            ], next_page_token=""),
        ]
        def download(url, target):
            save(target, partial if url == "summary" else {"steps": []})
        with patch.object(runner, "download", side_effect=download), patch.object(runner.time, "sleep"):
            code = runner.monitor(self.backend, state, self.output, 10, 1)
        self.assertEqual(code, 2)
        self.backend.page.assert_any_call(state["slug"], 10, None)
        self.backend.page.assert_any_call(state["slug"], 10, "page2")
        self.backend.status.assert_called_with(state["slug"], 10)
        report = runner.read_json(self.output / "result_report.json")
        self.assertEqual(report["experiment_summary"], partial)
        self.assertEqual((self.output / "results" / "kernel.log").read_text(), "actual log")
        self.assertEqual(runner.read_json(self.output / "receipt.json")["downloaded_files"], 2)
        self.assertIn("private experiment collected", self.log.read_text())

    def test_platform_error_collects_evidence_and_cannot_return_success(self):
        state = self.launch()
        self.backend.status.return_value = ("ERROR", "runtime failed")
        self.backend.page.return_value = SimpleNamespace(
            log="failure log", files=[], next_page_token="",
        )
        self.assertEqual(runner.monitor(self.backend, state, self.output, 10, 1), 3)
        report = runner.read_json(self.output / "result_report.json")
        self.assertEqual(report["platform_status"], "ERROR")
        self.assertIsNone(report["experiment_summary"])
        self.assertEqual((self.output / "results" / "kernel.log").read_text(), "failure log")

    def test_complete_summary_succeeds_and_result_logging_is_idempotent(self):
        state = self.launch()
        self.backend.page.return_value = SimpleNamespace(log="", files=[
            SimpleNamespace(file_name="memory_summary.json", url="summary"),
        ], next_page_token="")
        with patch.object(runner, "download",
                          side_effect=lambda url, target: save(target, {"complete": True, "arms": {}})):
            self.assertEqual(runner.monitor(self.backend, state, self.output, 10, 1), 0)
            self.assertEqual(runner.monitor(self.backend, state, self.output, 10, 1), 0)
        self.assertEqual(self.log.read_text().count("private experiment collected"), 1)

    def test_truncated_download_does_not_replace_a_saved_result(self):
        target = self.root / "result.json"
        target.write_text("previous receipt", encoding="utf-8")
        response = Mock()
        response.headers = {"Content-Length": "50"}
        response.iter_content.return_value = [b"short"]
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        with patch("requests.get", return_value=response), \
                self.assertRaisesRegex(RuntimeError, "Incomplete output"):
            runner.download("https://example.invalid/output", target)
        self.assertEqual(target.read_text(), "previous receipt")

    def test_unsafe_remote_paths_and_repeated_pages_fail(self):
        state = self.launch()
        for name in ("../escape.json", "C:/escape.json", r"..\escape.json"):
            self.backend.page.return_value = SimpleNamespace(
                log="", files=[SimpleNamespace(file_name=name, url="bad")], next_page_token="",
            )
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Unsafe"):
                runner.collect(self.backend, state, self.output)
        self.backend.page.return_value = SimpleNamespace(log="", files=[], next_page_token="same")
        with patch.object(runner.time, "sleep"), self.assertRaisesRegex(RuntimeError, "repeated"):
            runner.collect(self.backend, state, self.output)

    def test_transient_reads_retry_but_auth_errors_fail_immediately(self):
        operation = Mock(side_effect=[requests.Timeout("temporary"), "ok"])
        with patch.object(runner.time, "sleep"):
            self.assertEqual(runner.retry_read(operation), "ok")
        response = requests.Response()
        response.status_code = 403
        operation = Mock(side_effect=requests.HTTPError("forbidden", response=response))
        with self.assertRaises(requests.HTTPError):
            runner.retry_read(operation)
        operation.assert_called_once()

    def test_monitor_deadline_does_not_push_or_claim_remote_was_stopped(self):
        state = self.launch()
        self.backend.status.return_value = ("RUNNING", "")
        with patch.object(runner.time, "monotonic", side_effect=[0, 2]):
            self.assertEqual(runner.monitor(self.backend, state, self.output, 1, 1), 4)
        self.backend.push.assert_called_once()
        self.backend.page.assert_not_called()
        self.assertEqual(runner.read_json(self.output / "receipt.json")["phase"],
                         "monitor_deadline_remote_may_still_run")

    def test_resume_never_pushes_and_checks_receipt_hashes_before_auth(self):
        self.launch()
        self.backend.push.reset_mock()
        with patch("sys.argv", ["run", "resume", "--output", str(self.output)]), \
                patch.object(runner, "KaggleBackend", return_value=self.backend), \
                patch.object(runner, "monitor", return_value=0) as monitor:
            self.assertEqual(runner.main(), 0)
        self.backend.push.assert_not_called()
        self.assertEqual(monitor.call_args.args[1]["version"], 10)
        metadata_path = self.output / "package" / "kernel-metadata.json"
        metadata = runner.read_json(metadata_path)
        metadata["enable_internet"] = True
        save(metadata_path, metadata)
        with patch("sys.argv", ["run", "resume", "--output", str(self.output)]), \
                patch.object(runner, "KaggleBackend") as backend, \
                self.assertRaisesRegex(ValueError, "Receipt/package mismatch"):
            runner.main()
        backend.assert_not_called()

    def test_explicit_recovery_uses_expected_version_without_repush(self):
        self.backend.push.side_effect = requests.Timeout("ambiguous")
        with self.assertRaises(requests.Timeout):
            self.launch()
        self.backend.push.reset_mock()
        with patch("sys.argv", ["run", "resume", "--output", str(self.output),
                                "--recover-version", "10"]), \
                patch.object(runner, "KaggleBackend", return_value=self.backend), \
                patch.object(runner, "monitor", return_value=0) as monitor:
            self.assertEqual(runner.main(), 0)
        self.assertEqual(monitor.call_args.args[1]["version"], 10)
        self.backend.push.assert_not_called()


if __name__ == "__main__":
    unittest.main()
