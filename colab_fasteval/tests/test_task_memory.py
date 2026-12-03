import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from colab_fasteval import _build_memory_arm as builder


memory = runpy.run_path(str(builder.SKILL / "scripts" / "memory.py"))


class TaskMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "workspace"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("config", "core.autocrlf", "false")
        self.source = self.root / "example.py"
        self.source.write_text('license_name = "MIT"\n', encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.git("branch", "_swegemma_baseline")

    def git(self, *args):
        return memory["git"](self.root, *args)

    def edit(self, text='license_name = "Apache-2.0"\n'):
        self.source.write_text(text, encoding="utf-8")

    def test_candidate_survives_rollback_without_becoming_a_truth_label(self):
        self.edit()
        observation = "REJECTED: test expects MIT; task asks for Apache-2.0"
        number = memory["record_candidate"](self.root, observation)
        self.git("restore", "example.py")
        memory["record_after"](self.root, number)
        result = memory["recall"](self.root)
        candidate = result["latest_candidates"][0]
        directory, _ = memory["load"](self.root)
        self.assertIn('license_name = "Apache-2.0"', (directory / "candidate_1.diff").read_text())
        self.assertEqual(candidate["gate_observation"], observation)
        self.assertFalse(candidate["currently_applied"])
        self.assertIn("NOT current source", candidate["failure_scope"])
        self.assertIn('"action":"show"', result["actions"])
        self.assertTrue(candidate["post_gate_recorded"])
        self.assertEqual(self.git("status", "--porcelain"), b"")
        self.edit()
        self.assertTrue(memory["recall"](self.root)["latest_candidates"][0]["currently_applied"])

    def test_task_isolation_stale_state_and_corrupt_candidate_fail_explicitly(self):
        self.edit()
        memory["record_candidate"](self.root, "ACCEPTED")
        directory, state = memory["load"](self.root)
        state["workspace"] = str(self.root / "other-task")
        memory["save"](directory, state)
        with self.assertRaisesRegex(ValueError, "foreign"):
            memory["recall"](self.root)
        state["workspace"] = str(self.root.resolve())
        memory["save"](directory, state)
        (directory / "candidate_1.diff").write_text("corrupt", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "checksum"):
            memory["recall"](self.root)
        (directory / "state.json").write_text("{", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            memory["recall"](self.root)

    def test_recall_is_bounded_and_excludes_transient_executor_files(self):
        directory, state = memory["load"](self.root)
        state["note"] = "\U0001f4a1" * 2000
        memory["save"](directory, state)
        for _ in range(3):
            self.edit("# " + "\U0001f4a1" * 10000 + "\n")
            memory["record_candidate"](self.root, "REJECTED " + "\U0001f4a1" * 10000)
        (self.root / ".adk_exec_new.py").write_text("# ephemeral", encoding="utf-8")
        result = memory["recall"](self.root)
        self.assertLessEqual(len(json.dumps(result, ensure_ascii=True)), 4000)
        self.assertTrue(result["latest_candidates"][-1]["currently_applied"])
        self.assertIn("truncated", result["latest_candidates"][-1]["patch_preview"])

    def test_recall_preserves_changes_and_named_failure_after_verbose_context(self):
        relative = "docs_src/metadata/tutorial_license_example.py"
        self.source = self.root / relative
        self.source.parent.mkdir(parents=True)
        self.git("mv", "example.py", relative)
        context = "# unchanged context\n" * 100
        self.source.write_text(context + 'license_name = "MIT"\n', encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "context baseline")
        self.git("branch", "-f", "_swegemma_baseline")
        self.edit(context + 'license_name = "Apache-2.0"\n')
        node = "tests/test_metadata.py::test_openapi_schema"
        observation = (
            "REJECTED: your edit makes 1 existing test(s) fail that passed on the original code: "
            + node + "\n--- first failure ---\n" + "unchanged diagnostic context\n" * 100
            + "E       assert actual_schema == expected_schema\n"
        )
        number = memory["record_candidate"](self.root, observation)
        self.git("restore", relative)
        memory["record_after"](self.root, number)
        result = memory["recall"](self.root)
        candidate = result["latest_candidates"][0]
        self.assertIn("example.py", candidate["patch_preview"])
        self.assertIn('-license_name = "MIT"', candidate["patch_preview"])
        self.assertIn('+license_name = "Apache-2.0"', candidate["patch_preview"])
        self.assertIn(node, candidate["gate_observation"])
        self.assertIn("assert actual_schema == expected_schema", candidate["gate_observation"])
        self.assertFalse(candidate["currently_applied"])
        self.assertLessEqual(len(json.dumps(result, ensure_ascii=True)), 4000)
        self.assertEqual(self.git("status", "--porcelain"), b"")

    def test_checkpoint_retains_both_sides_of_a_rename(self):
        self.git("mv", "example.py", "renamed.py")
        memory["record_candidate"](self.root, "ACCEPTED")
        directory, _ = memory["load"](self.root)
        patch_text = (directory / "candidate_1.diff").read_text(encoding="utf-8")
        self.assertIn("deleted file mode", patch_text)
        self.assertIn("new file mode", patch_text)
        self.git("restore", "--staged", "--worktree", ".")
        (self.root / "renamed.py").unlink(missing_ok=True)
        self.git("apply", str(directory / "candidate_1.diff"))
        self.assertFalse(self.source.exists())
        self.assertTrue((self.root / "renamed.py").exists())

    def test_materialized_script_finds_task_without_cwd_or_module_import_assumptions(self):
        self.edit()
        memory["record_candidate"](self.root, "REJECTED: observed failure")
        wrapper_dir = Path(self.temporary.name) / "materialized"
        wrapper_dir.mkdir()
        script = str(builder.SKILL / "scripts" / "memory.py")
        result = subprocess.run(
            [os.sys.executable, "-c",
             "import runpy,sys; sys.argv=['memory.py','--action','recall']; runpy.run_path("
             + repr(script) + ",run_name='__main__')"],
            cwd=wrapper_dir, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=str(self.root)), timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["candidate_count"], 1)

    def test_omitting_action_infers_note_or_show_instead_of_silent_recall(self):
        self.edit()
        memory["record_candidate"](self.root, "REJECTED: observed failure")
        script = str(builder.SKILL / "scripts" / "memory.py")

        def run(*argv):
            return subprocess.run(
                [os.sys.executable, script, *argv], cwd=self.root, capture_output=True,
                text=True, env=dict(os.environ, PYTHONPATH=str(self.root)), timeout=30,
            )

        noted = run("--note", "Contract: keep MIT. Change: none. Check: NOT RUN")
        self.assertEqual(noted.returncode, 0, noted.stderr)
        self.assertIn("saved unverified agent note", noted.stdout)
        recalled = json.loads(run("--action", "recall").stdout)
        self.assertIn("keep MIT", recalled["note_unverified"])
        shown = run("--candidate", "1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("PATCH_CHARS", shown.stdout)
        self.assertEqual(json.loads(run().stdout)["candidate_count"], 1)

    def test_builder_isolates_evidence_with_identical_protocol_and_refuses_overwrite(self):
        output = Path(self.temporary.name) / "arms"
        baseline = builder.hashes(builder.SOURCE)
        builder.build(output)
        self.assertEqual(builder.hashes(builder.SOURCE), baseline)
        control = builder.hashes(output / "N_none")
        changed = {
            name for name, digest in builder.hashes(output / "M_memory").items()
            if control.get(name) != digest
        }
        self.assertEqual(changed, {
            "skills/submit-gate/scripts/memory.py", "skills/task-memory/scripts/memory.py",
        })
        instructions = (output / "M_memory" / "sub_agents" / "prompts" / "fixer.md").read_text(encoding="utf-8")
        self.assertTrue(instructions.startswith("## FIRST TOOL CALL: task-memory recall"))
        self.assertNotIn("READ THIS FIRST (this is the single most important rule)", instructions)
        retry = instructions.split("5. RETRY RULE:", 1)[1]
        self.assertTrue(retry.startswith(" FIRST call the run_skill_script tool"))
        self.assertIn('args={"action":"show","candidate":1', instructions)
        self.assertIn("save a brief task-memory note", instructions)
        self.assertNotIn("run ONE focused existing test", instructions)
        self.assertNotIn("make NO more tool calls.\n4.", instructions)
        with self.assertRaises(FileExistsError):
            builder.build(output)

    def test_actual_gate_rollbacks_and_best_restore_match_control(self):
        output = Path(self.temporary.name) / "arms"
        builder.build(output)
        gate = output / "M_memory" / "skills" / "submit-gate" / "scripts" / "check.py"
        home = Path(self.temporary.name) / "home"
        home.mkdir()
        with patch.dict(os.environ, HOME=str(home), PYTHONPATH=str(self.root)):
            namespace = runpy.run_path(str(gate))
            memory["recall"](self.root)
            # A broken checkpoint must never become an ACCEPTED fallback.
            def fail(*args):
                raise ValueError("broken state")

            with patch.dict(namespace["memory"], record_candidate=fail):
                with self.assertRaisesRegex(ValueError, "broken state"):
                    namespace["_finalize"]("ACCEPTED")
            for attempt in range(1, 4):
                self.edit(f"answer = {attempt}\n")
                with contextlib.redirect_stdout(io.StringIO()):
                    namespace["_finalize"]("REJECTED: makes 1 existing test(s) fail")
                if attempt < 3:
                    self.assertEqual(self.git("diff"), b"")
            self.assertEqual(self.source.read_text(), "answer = 1\n")
            recalled = memory["recall"](self.root)
            self.assertEqual(
                [a["id"] for a in recalled["latest_candidates"] if a["currently_applied"]], [1]
            )
            self.edit("answer = 999\n")
            with contextlib.redirect_stdout(io.StringIO()):
                namespace["_finalize"]("ACCEPTED")
            self.assertEqual(self.source.read_text(), "answer = 1\n")
            self.assertEqual(memory["recall"](self.root)["candidate_count"], 3)

    def test_guard_restores_forbidden_test_edits_and_non_python_production(self):
        test = self.root / "tests" / "test_license.py"
        test.parent.mkdir()
        test.write_text('expected = "MIT"\n')
        config = self.root / "pyproject.toml"
        config.write_text('[project]\nname = "old"\n')
        self.git("add", ".")
        self.git("commit", "-qm", "test and production metadata")
        self.git("branch", "-f", "_swegemma_baseline")
        memory["recall"](self.root)
        namespace = runpy.run_path(str(builder.SKILL / "scripts" / "check.py"))
        with patch.dict(os.environ, PYTHONPATH=str(self.root)):
            self.edit()
            test.write_text('expected = "Apache-2.0"\n')
            config.write_text('[project]\nname = "new"\n')
            with contextlib.redirect_stdout(io.StringIO()) as output:
                namespace["main"]()
        self.assertIn("forbidden", output.getvalue())
        self.assertEqual(test.read_text(), 'expected = "MIT"\n')
        self.assertEqual(config.read_text(), '[project]\nname = "old"\n')
        self.assertEqual(self.git("diff"), b"")
        self.assertFalse(memory["recall"](self.root)["latest_candidates"][0]["currently_applied"])

    def test_guard_preserves_injected_harness_and_control_hides_saved_evidence(self):
        harness = self.root / "conftest.py"
        harness.write_text("# trusted harness\n")
        memory["recall"](self.root)
        directory, state = memory["load"](self.root)
        harness.write_text("# forbidden change\n")
        namespace = runpy.run_path(str(builder.SKILL / "scripts" / "check.py"))
        self.git("add", "-N", ".")
        forbidden = namespace["forbidden_changes"](self.root, state)
        self.assertEqual(forbidden, ["conftest.py"])
        memory["restore_paths"](self.root, state["protected_tree"], forbidden)
        self.assertEqual(harness.read_text(), "# trusted harness\n")
        self.edit()
        memory["record_candidate"](self.root, "REJECTED")
        self.git("restore", "example.py")
        globals_ = memory["recall"].__globals__
        with patch.dict(globals_, EVIDENCE_ENABLED=False):
            recalled = memory["recall"](self.root)
        self.assertEqual(recalled["candidate_count"], 0)
        self.assertEqual(recalled["latest_candidates"], [])
        self.assertEqual(recalled["note_unverified"], "")
        self.assertEqual(json.loads((directory / "state.json").read_text())["attempts"][0]["id"], 1)

    def test_gate_error_and_baseline_comparison_restore_edits_without_accepting(self):
        memory["recall"](self.root)
        self.edit()
        _, state = memory["load"](self.root)
        namespace = runpy.run_path(str(builder.SKILL / "scripts" / "check.py"))
        globals_ = namespace["evaluate"].__globals__
        with patch.dict(globals_, pick_tests=lambda *args: ["tests/test_example.py"],
                        pytest_result=lambda *args: (1, {"tests/test_example.py::test_value"}, "FAILED")):
            self.assertTrue(namespace["evaluate"](self.root, state, ["example.py"]).startswith("ACCEPTED"))
        self.assertIn("Apache-2.0", self.source.read_text())
        def result(root, files):
            if "MIT" in self.source.read_text():
                raise RuntimeError("baseline timeout")
            return 1, {"tests/test_example.py::test_value"}, "FAILED"
        with patch.dict(globals_, pick_tests=lambda *args: ["tests/test_example.py"], pytest_result=result):
            with self.assertRaisesRegex(RuntimeError, "baseline timeout"):
                namespace["evaluate"](self.root, state, ["example.py"])
        self.assertIn("Apache-2.0", self.source.read_text())
        with patch.dict(
            globals_, pick_tests=lambda *args: ["tests/test_example.py"],
            pytest_result=lambda root, files: (
                (0, set(), "") if "MIT" in self.source.read_text()
                else (2, {"tests/test_example.py"}, "ERROR collecting tests/test_example.py")
            ),
        ):
            verdict = namespace["evaluate"](self.root, state, ["example.py"])
        self.assertIn("breaks import/collection", verdict)
        self.assertGreater(namespace["_score"](verdict),
                           namespace["_score"]("REJECTED: makes 6 existing test(s) fail"))

    def test_pytest_settings_are_protected_but_dependency_metadata_is_not(self):
        config = self.root / "pyproject.toml"
        original = '[project]\nname = "old"\n[tool.pytest.ini_options]\naddopts = "-q"\n'
        config.write_text(original)
        self.git("add", ".")
        self.git("commit", "-qm", "production and pytest config")
        self.git("branch", "-f", "_swegemma_baseline")
        memory["recall"](self.root)
        _, state = memory["load"](self.root)
        namespace = runpy.run_path(str(builder.SKILL / "scripts" / "check.py"))
        config.write_text(original.replace('name = "old"', 'name = "new"'))
        self.assertEqual(namespace["forbidden_changes"](self.root, state), [])
        self.assertEqual(namespace["production_paths"](self.root, state["base"]), ["pyproject.toml"])
        config.write_text(original.replace('addopts = "-q"', 'addopts = "--ignore=tests"'))
        self.assertEqual(namespace["forbidden_changes"](self.root, state), ["pyproject.toml"])

    def test_gate_cli_reports_corruption_as_failure_not_accepted(self):
        memory["recall"](self.root)
        directory, _ = memory["load"](self.root)
        (directory / "state.json").write_text("{broken")
        result = subprocess.run(
            [os.sys.executable, str(builder.SKILL / "scripts" / "check.py")],
            cwd=self.root, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=str(self.root)), timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("REJECTED: GATE_ERROR", result.stderr)
        self.assertNotIn("ACCEPTED", result.stdout)

    def test_gate_rollback_handles_new_and_deleted_production_files(self):
        memory["recall"](self.root)
        new = self.root / "replacement.py"
        new.write_text("answer = 42\n")
        self.source.unlink()
        self.git("add", "-N", ".")
        gate = runpy.run_path(str(builder.SKILL / "scripts" / "check.py"))
        with contextlib.redirect_stdout(io.StringIO()):
            gate["_finalize"]("REJECTED: candidate fails its contract", self.root)
        self.assertFalse(new.exists())
        self.assertEqual(self.source.read_text(), 'license_name = "MIT"\n')
        self.assertEqual(self.git("status", "--porcelain"), b"")


if __name__ == "__main__":
    unittest.main()
