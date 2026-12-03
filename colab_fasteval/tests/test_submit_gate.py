import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
GATE = Path(os.environ.get(
    "GATE_SCRIPT",
    ROOT / "arms_gate_fix" / "G_startup" / "skills" / "submit-gate" / "scripts" / "check.py",
))


@unittest.skipIf(os.name == "nt", "The gate uses Linux shell commands")
class SubmitGateTests(unittest.TestCase):
    def run_gate(self, baseline, patched, test, plugin=False):
        with tempfile.TemporaryDirectory(prefix="submit_gate_test_") as temp:
            root = Path(temp)
            workspace = root / "workspace"
            workspace.mkdir()
            tests = workspace / "tests"
            tests.mkdir()
            (workspace / "case.py").write_text(baseline, encoding="utf-8")
            (tests / "test_case.py").write_text(test, encoding="utf-8")
            if plugin:
                (workspace / "gate_test_plugin.py").write_text("import case\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(workspace)], check=True)
            subprocess.run(["git", "add", "."], cwd=workspace, check=True)
            subprocess.run(
                ["git", "-c", "user.name=Gate Test", "-c", "user.email=gate@example.invalid",
                 "-c", "core.hooksPath=/dev/null", "commit", "-qm", "baseline"],
                cwd=workspace, check=True,
            )
            (workspace / "case.py").write_text(patched, encoding="utf-8")
            env = os.environ.copy()
            env["HOME"] = str(root)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
            env["PYTHONPATH"] = os.pathsep.join((str(workspace), env.get("PYTHONPATH", "")))
            if plugin:
                env["PYTEST_PLUGINS"] = "gate_test_plugin"
            else:
                env.pop("PYTEST_PLUGINS", None)
            result = subprocess.run(
                [sys.executable, str(GATE)], cwd=workspace, env=env,
                capture_output=True, text=True, timeout=60, check=True,
            )
            return result.stdout

    def test_pytest_plugin_startup_type_error_is_rejected(self):
        output = self.run_gate(
            "VALUE = 1\n",
            "from dataclasses import dataclass\n"
            "@dataclass\n"
            "class Broken:\n"
            "    defaulted: int = 1\n"
            "    required: int\n"
            "VALUE = 1\n",
            "from case import VALUE\n\ndef test_value():\n    assert VALUE == 1\n",
            plugin=True,
        )
        self.assertIn("REJECTED: pytest did not complete normally", output)
        self.assertIn("TypeError: non-default argument", output)
        self.assertIn("Reply RETRY", output)
        self.assertNotIn("Call submit_patch now", output)

    def test_preexisting_test_failure_is_not_new(self):
        output = self.run_gate(
            "VALUE = 1\n", "VALUE = 2\n",
            "def test_preexisting():\n    assert False\n",
        )
        self.assertIn("ACCEPTED: syntax OK; no NEW test failures", output)
        self.assertIn("Call submit_patch now", output)

    def test_new_existing_test_failure_is_rejected(self):
        output = self.run_gate(
            "VALUE = 1\n", "VALUE = 2\n",
            "from case import VALUE\n\ndef test_value():\n    assert VALUE == 1\n",
        )
        self.assertIn("REJECTED: your edit makes 1 existing test(s) fail", output)
        self.assertIn("Reply RETRY", output)

    def test_incomplete_original_run_is_inconclusive(self):
        output = self.run_gate(
            "raise ValueError('baseline startup failure')\n",
            "raise ValueError('patched startup failure')\n",
            "def test_value():\n    assert True\n",
            plugin=True,
        )
        self.assertIn("REJECTED: cannot compare tests", output)
        self.assertIn("baseline startup failure", output)
        self.assertIn("patched startup failure", output)
        self.assertNotIn("Call submit_patch now", output)

    def test_no_tests_collected_is_not_a_pass(self):
        output = self.run_gate(
            "VALUE = 1\n", "VALUE = 2\n",
            "from case import VALUE\n\n"
            "if VALUE == 1:\n"
            "    def test_value():\n"
            "        assert VALUE == 1\n",
        )
        self.assertIn("REJECTED: pytest did not complete normally", output)
        self.assertIn("exit 5", output)
        self.assertNotIn("Call submit_patch now", output)


if __name__ == "__main__":
    unittest.main()
