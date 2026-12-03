import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from kaggle_pkg.memory_runner import (
    WIRING_AFTER, WIRING_BEFORE, WIRING_CHECK_COMMAND, audit_trace, audit_wiring,
    run_experiment, wiring_task,
)


def step(author, name, args, observation=None):
    return {
        "tool_calls": [{"function_name": name, "arguments": args, "extra": {"author": author}}],
        "observation": observation or {},
    }


def stdout(text):
    return {"content": json.dumps({"stdout": text})}


def wiring_trace():
    return {"steps": [
        step("fixer", "run_skill_script", {
            "skill_name": "task-memory", "file_path": "scripts/memory.py",
            "args": {"action": "recall"},
        }, stdout(json.dumps({"current_fingerprint": "hash", "candidate_count": 0, "latest_candidates": []}))),
        step("fixer", "edit_file", {"filepath": "LICENSE"}),
        step("fixer", "run_command", {"command": WIRING_CHECK_COMMAND}, stdout("WIRING_ASSERT_OK\n")),
        step("fixer", "run_skill_script", {
            "skill_name": "task-memory", "file_path": "scripts/memory.py",
            "args": {"action": "note", "note": "Check passed"},
        }, stdout("TASK_MEMORY: saved unverified agent note\n")),
        step("verifier", "run_skill_script", {
            "skill_name": "submit-gate", "file_path": "scripts/check.py",
        }, stdout("ACCEPTED: regression check.\nCall submit_patch now.\n")),
        step("verifier", "submit_patch", {}),
    ]}


class MemoryKaggleAuditTests(unittest.TestCase):
    def test_fixture_runs_real_scripts_check_and_gate_without_benchmark_solving(self):
        scripts = Path(__file__).resolve().parents[1] / "skill_task_memory" / "scripts"
        fixture = wiring_task({"repo": "fastapi/fastapi", "base_commit": "base"})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def git(*args):
                return subprocess.run(
                    ["git", "-C", str(root), *args], check=True, capture_output=True
                )
            git("init", "-q")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Test")
            git("config", "core.autocrlf", "false")
            (root / "LICENSE").write_text(WIRING_BEFORE + "\n\nPreserved body.\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "wiring fixture")
            env = dict(os.environ, PYTHONPATH=str(root))
            def script(name, *args):
                return subprocess.run(
                    [sys.executable, str(scripts / name), *args], cwd=root,
                    env=env, check=True, capture_output=True, text=True, timeout=30,
                ).stdout
            self.assertEqual(json.loads(script("memory.py", "--action", "recall"))["candidate_count"], 0)
            patch_file = root / ".git" / "candidate.diff"
            patch_file.write_text(fixture["patch"], encoding="utf-8")
            git("apply", str(patch_file))
            command = shlex.split(WIRING_CHECK_COMMAND)
            check = subprocess.run(
                [sys.executable, *command[1:]], cwd=root, env=env, check=True,
                capture_output=True, text=True, timeout=30,
            )
            self.assertIn("WIRING_ASSERT_OK", check.stdout)
            self.assertIn("saved unverified", script("memory.py", "--action", "note", "--note", "Check passed"))
            gate = script("check.py")
            self.assertTrue(gate.startswith("ACCEPTED"), gate)
            self.assertIn("Call submit_patch now", gate)
            recalled = json.loads(script("memory.py", "--action", "recall"))
            self.assertTrue(recalled["gate_finalized"])
            self.assertTrue(recalled["latest_candidates"][0]["currently_applied"])

    def test_synthetic_fixture_oracle_fails_baseline_and_passes_exact_patch(self):
        template = {"instance_id": "fastapi_14492", "repo": "fastapi/fastapi",
                    "base_commit": "base", "problem_statement": "original benchmark issue",
                    "patch": "original", "test_patch": "original", "created_at": "2026-01-01"}
        fixture = wiring_task(template)
        self.assertEqual(template["patch"], "original")
        self.assertNotEqual(fixture["problem_statement"], template["problem_statement"])
        self.assertNotEqual(fixture["test_patch"], template["test_patch"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def git(*args):
                subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
            git("init", "-q")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Test")
            git("config", "core.autocrlf", "false")
            license = root / "LICENSE"
            license.write_text(WIRING_BEFORE + "\n\nOriginal body must survive.\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "fixture")
            oracle_patch = root / ".git" / "oracle.diff"
            oracle_patch.write_text(fixture["test_patch"], encoding="utf-8")
            git("apply", str(oracle_patch))
            oracle = runpy.run_path(str(root / "test_memory_wiring_probe.py"))["test_memory_wiring_probe"]
            original_cwd = Path.cwd()
            try:
                os.chdir(root)
                with self.assertRaises(AssertionError):
                    oracle()
                candidate = root / ".git" / "candidate.diff"
                candidate.write_text(fixture["patch"], encoding="utf-8")
                git("apply", str(candidate))
                oracle()
                self.assertEqual(license.read_text(), WIRING_AFTER + "\n\nOriginal body must survive.\n")
            finally:
                os.chdir(original_cwd)

    def test_wiring_recognizes_note_saved_when_action_key_is_omitted(self):
        trace = wiring_trace()
        trace["steps"][3] = step("fixer", "run_skill_script", {
            "skill_name": "task-memory", "file_path": "scripts/memory.py",
            "args": {"note": "Check passed"},
        }, stdout("TASK_MEMORY: saved unverified agent note\n"))
        self.assertTrue(audit_wiring(trace)["valid"])
        trace["steps"][3]["observation"] = stdout(json.dumps({
            "current_fingerprint": "hash", "candidate_count": 0, "latest_candidates": [],
        }))
        result = audit_wiring(trace)
        self.assertFalse(result["valid"])
        self.assertIn("note", result["missing"])

    def test_wiring_requires_successful_check_note_gate_and_native_submit_in_order(self):
        self.assertTrue(audit_wiring(wiring_trace())["valid"])
        for missing in (2, 3, 4, 5):
            trace = wiring_trace()
            del trace["steps"][missing]
            with self.subTest(missing=missing):
                self.assertFalse(audit_wiring(trace)["valid"])
        trace = wiring_trace()
        trace["steps"][2]["observation"] = stdout("AssertionError")
        self.assertFalse(audit_wiring(trace)["valid"])
        trace = wiring_trace()
        trace["steps"][-1], trace["steps"][-2] = trace["steps"][-2], trace["steps"][-1]
        self.assertFalse(audit_wiring(trace)["valid"])

    def test_timeout_without_trace_is_unavailable_not_zero_observed_recalls(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            servers = [Mock() for _ in range(4)]
            with patch("kaggle_pkg.memory_runner.subprocess.run",
                       side_effect=subprocess.TimeoutExpired("eval", 240)):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(RuntimeError, "smoke incomplete"):
                        run_experiment(
                            root, {arm: root / arm for arm in ("N_none", "M_memory")},
                            root / "tasks.jsonl", ["fastapi_14492"], root / "snapshots",
                            ["url"] * 4, servers, wiring_agent=root / "wiring",
                            wiring_tasks=root / "wiring_tasks.jsonl",
                        )
            records = json.loads((root / "memory_progress.json").read_text())["passes"]
            self.assertEqual(len(records), 1)
            self.assertTrue(records[0]["timed_out"])
            self.assertIsNone(records[0]["solved"])
            self.assertEqual(records[0]["scoring_status"], "unavailable")
            self.assertEqual(records[0]["recall_audit_status"], "unavailable")
            self.assertIsNone(records[0]["first_recalls"])
            self.assertIsNone(records[0]["fixer_invocations"])
            self.assertIsNone(records[0]["recall_payloads"])
            self.assertFalse((root / "memory_summary.json").exists())
            for server in servers:
                server.stop.assert_called_once()

    def test_requires_recall_response_on_each_fixer_invocation(self):
        args = {"skill_name": "task-memory", "file_path": "scripts/memory.py", "args": {"action": "recall"}}
        observation = {"content": json.dumps({"stdout": json.dumps({
            "current_fingerprint": "hash", "candidate_count": 1, "latest_candidates": [],
        })})}
        first = step("fixer", "run_skill_script", args, observation)
        trace = {"steps": [first, step("verifier", "get_status", {}), first]}
        self.assertTrue(audit_trace(trace)["valid"])
        trace["steps"][-1] = step("fixer", "read_file", {"filepath": "wrong.py"})
        self.assertFalse(audit_trace(trace)["valid"])
        self.assertFalse(audit_trace({"steps": [step("fixer", "run_skill_script", args)]})["valid"])

    def test_late_working_recall_does_not_hide_two_noncompliant_invocations(self):
        args = {"skill_name": "task-memory", "file_path": "scripts/memory.py", "args": {"action": "recall"}}
        observation = {"content": json.dumps({"stdout": json.dumps({
            "current_fingerprint": "hash", "candidate_count": 2, "latest_candidates": [],
        })})}
        trace = {"steps": [
            step("fixer", "run_command", {"command": "python3 scripts/memory.py --action recall"}),
            step("verifier", "run_skill_script", {"skill_name": "submit-gate"}),
            step("fixer", "get_status", {}),
            step("verifier", "run_skill_script", {"skill_name": "submit-gate"}),
            step("fixer", "run_skill_script", args, observation),
        ]}
        result = audit_trace(trace)
        self.assertEqual((result["invocations"], result["first_recalls"], result["recall_payloads"]), (3, 1, 1))
        self.assertFalse(result["valid"])

    def test_exact_paired_schedule_and_separate_smoke(self):
        args = {"skill_name": "task-memory", "file_path": "scripts/memory.py", "args": {"action": "recall"}}
        observation = {"content": json.dumps({"stdout": json.dumps({
            "current_fingerprint": "hash", "candidate_count": 0, "latest_candidates": [],
        })})}

        def fake_eval(command, **kwargs):
            output = Path(command[command.index("--results-dir") + 1])
            ids = [command[i + 1] for i, value in enumerate(command) if value == "--task-id"]
            rows = [{"instance_id": task, "resolved": True} for task in ids]
            (output / "task_results.jsonl").write_text("\n".join(json.dumps(row) for row in rows))
            if output.parent.name in {"N_none", "M_memory"}:
                (output / "traces").mkdir()
                calls = [
                    ("fixer", "run_skill_script", args),
                    *[("fixer", "read_file", {}) for _ in range(7)],
                    ("verifier", "run_skill_script", {"skill_name": "submit-gate"}),
                    ("fixer", "run_skill_script", args),
                    ("fixer", "read_file", {}),
                    ("fixer", "edit_file", {}),
                    ("verifier", "run_skill_script", {"skill_name": "submit-gate"}),
                    ("fixer", "run_skill_script", args),
                ]
                budget = int(command[command.index("--max-tool-calls") + 1])
                budget_error = {"content": json.dumps({"stdout": "", "stderr": json.dumps({
                    "status": "error", "error_type": "BudgetExceeded",
                })})}
                trace = {"steps": [
                    step(author, name, options, observation if index < budget else budget_error)
                    for index, (author, name, options) in enumerate(calls)
                ]}
                if output.name == "smoke":
                    trace = wiring_trace()
                    self.assertTrue(command[command.index("--tasks") + 1].endswith("wiring_tasks.jsonl"))
                    self.assertTrue(command[command.index("--submission-dir") + 1].endswith("wiring"))
                for task in ids:
                    (output / "traces" / f"trace_{task}.json").write_text(json.dumps(trace))
                if output.name == "smoke":
                    self.assertEqual(kwargs["timeout"], 240)
            return Mock(returncode=0)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ids = ["fastapi_14492"] + [f"task_{n}" for n in range(25)]
            servers = [Mock() for _ in range(4)]
            with patch("kaggle_pkg.memory_runner.subprocess.run", side_effect=fake_eval):
                with contextlib.redirect_stdout(io.StringIO()):
                    run_experiment(root, {name: root / name for name in ("N_none", "M_memory")},
                                   root / "tasks.jsonl", ids, root / "snapshots", ["url"] * 4, servers,
                                   wiring_agent=root / "wiring", wiring_tasks=root / "wiring_tasks.jsonl")
            records = json.loads((root / "memory_progress.json").read_text())["passes"]
            self.assertEqual(len(records), 9)
            self.assertEqual(records[0]["recall_audits"]["fastapi_14492"]["recall_payloads"], 1)
            self.assertTrue(records[0]["wiring_audits"]["fastapi_14492"]["valid"])
            self.assertTrue(all(
                record["recall_audits"]["fastapi_14492"]["recall_payloads"] == 3
                for record in records if record["round"] > 0
            ))
            for gpu in range(4):
                pair = [r for r in records if r["gpu"] == gpu and r["round"] > 0]
                expected = ["M_memory", "N_none"] if gpu % 2 == 0 else ["N_none", "M_memory"]
                self.assertEqual([r["arm"] for r in pair], expected)
            summary = json.loads((root / "memory_summary.json").read_text())
            self.assertEqual(summary["totals_out_of_104"], {"N_none": 104, "M_memory": 104})
            self.assertEqual(summary["recall_valid_tasks_out_of_104"], 104)
            self.assertEqual(summary["delivery_by_arm_out_of_104"], {"N_none": 104, "M_memory": 104})
            self.assertFalse(summary["exploratory_score_signal"])
            for server in servers:
                server.stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
