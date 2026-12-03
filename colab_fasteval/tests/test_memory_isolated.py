import concurrent.futures
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from kaggle_pkg.memory_isolated_runner import paired_plan, proc_stat, run_experiment, run_task


@unittest.skipUnless(sys.platform == "linux", "process-tree tests require Linux /proc")
class IsolatedTaskTests(unittest.TestCase):
    def test_failure_stop_kills_active_detached_descendant_and_prevents_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            event = threading.Event()
            event.set()
            skipped = run_task(
                [sys.executable, "-c", "raise RuntimeError('must not launch')"],
                root / "skipped", os.environ, "skip", 10, time.monotonic() + 10,
                cancel_event=event)
            self.assertEqual(skipped["status"], "not_started_cancelled")
            self.assertFalse((root / "skipped").exists())
            event.clear()
            result_dir = root / "running"
            code = (
                "import json,pathlib,subprocess,sys,time; "
                "root=pathlib.Path(sys.argv[1]).parent; "
                "(root/'task_results.jsonl').write_text(json.dumps("
                "{'instance_id':'running','resolved':True})+'\\n'); "
                "(root/'traces').mkdir(); "
                "(root/'traces'/'trace_running.json').write_text('{'); "
                "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'],"
                "start_new_session=True); "
                "open(sys.argv[1],'w').write(str(p.pid)); time.sleep(60)"
            )
            timer = threading.Timer(0.7, event.set)
            timer.start()
            try:
                record = run_task(
                    [sys.executable, "-c", code, str(result_dir / "child.pid")],
                    result_dir, os.environ, "running", 10, time.monotonic() + 12,
                    cancel_event=event)
            finally:
                timer.cancel()
            self.assertEqual(record["status"], "cancelled_failure_streak")
            self.assertTrue(record["graded"])
            self.assertTrue(record["result"]["resolved"])
            self.assertIn("Invalid trace", record["trace_error"])
            child = proc_stat(int((result_dir / "child.pid").read_text()))
            self.assertTrue(child is None or child[0] == "Z", child)

    def test_timeout_kills_detached_descendant_not_other_task(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            slow_dir = root / "slow"
            fast_dir = root / "fast"
            slow_code = (
                "import os,subprocess,sys,time; "
                "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'],"
                "start_new_session=True); "
                "open(sys.argv[1],'w').write(str(p.pid)); time.sleep(60)"
            )
            fast_code = (
                "import json,sys,time; time.sleep(1.2); "
                "open(sys.argv[1],'w').write(json.dumps({'instance_id':'fast','resolved':True})+'\\n')"
            )
            deadline = time.monotonic() + 10
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                slow = pool.submit(
                    run_task, [sys.executable, "-c", slow_code, str(slow_dir / "child.pid")],
                    slow_dir, os.environ, "slow", 0.7, deadline,
                )
                fast = pool.submit(
                    run_task, [sys.executable, "-c", fast_code, str(fast_dir / "task_results.jsonl")],
                    fast_dir, os.environ, "fast", 4, deadline,
                )
                timed_out, completed = slow.result(), fast.result()
            self.assertEqual(timed_out["status"], "task_timeout")
            self.assertFalse(timed_out["graded"])
            self.assertEqual(completed["status"], "completed")
            self.assertTrue(completed["result"]["resolved"])
            child_pid = int((slow_dir / "child.pid").read_text())
            state = proc_stat(child_pid)
            self.assertTrue(state is None or state[0] == "Z", state)

    def test_persisted_result_survives_timeout(self):
        with tempfile.TemporaryDirectory() as temporary:
            result_dir = Path(temporary) / "task"
            code = (
                "import json,sys,time; "
                "open(sys.argv[1],'w').write(json.dumps({'instance_id':'x','resolved':True})+'\\n'); "
                "time.sleep(60)"
            )
            result = run_task(
                [sys.executable, "-c", code, str(result_dir / "task_results.jsonl")],
                result_dir, os.environ, "x", 0.5, time.monotonic() + 5,
            )
            self.assertEqual(result["status"], "task_timeout")
            self.assertTrue(result["graded"])
            self.assertTrue(result["result"]["resolved"])

    def test_deadline_before_launch_is_not_a_scored_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            result_dir = Path(temporary) / "task"
            result = run_task(
                [sys.executable, "-c", "raise RuntimeError('should not run')"],
                result_dir, os.environ, "x", 10, time.monotonic() - 1,
            )
            self.assertEqual(result["status"], "not_started_deadline")
            self.assertFalse(result["graded"])
            self.assertFalse(result_dir.exists())

    def test_running_task_stopped_by_overall_deadline_is_distinguished(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = run_task(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                Path(temporary) / "task", os.environ, "x", 10, time.monotonic() + 0.5,
            )
            self.assertEqual(result["status"], "evaluation_deadline")
            self.assertFalse(result["graded"])

    def test_rejects_result_from_wrong_task(self):
        with tempfile.TemporaryDirectory() as temporary:
            result_dir = Path(temporary) / "task"
            code = ("import json,sys; open(sys.argv[1],'w').write("
                    "json.dumps({'instance_id':'other','resolved':True})+'\\n')")
            result = run_task(
                [sys.executable, "-c", code, str(result_dir / "task_results.jsonl")],
                result_dir, os.environ, "x", 5, time.monotonic() + 6,
            )
            self.assertEqual(result["status"], "invalid_result")
            self.assertFalse(result["graded"])
            self.assertIn("Unexpected result rows", result["result_error"])

    def test_partial_result_from_killed_process_is_explicitly_ungraded(self):
        with tempfile.TemporaryDirectory() as temporary:
            result_dir = Path(temporary) / "task"
            code = "import sys,time; open(sys.argv[1],'w').write('{'); time.sleep(60)"
            result = run_task(
                [sys.executable, "-c", code, str(result_dir / "task_results.jsonl")],
                result_dir, os.environ, "x", 0.5, time.monotonic() + 5,
            )
            self.assertEqual(result["status"], "task_timeout")
            self.assertFalse(result["graded"])
            self.assertIn("Invalid result JSON", result["result_error"])


class IsolatedScheduleTests(unittest.TestCase):
    def test_paired_plan_starts_all_jobs_without_waiting_for_an_arm(self):
        import threading

        barrier = threading.Barrier(32, timeout=10)
        tasks = [f"task_{index}" for index in range(8)]
        plan = paired_plan(tasks)
        self.assertEqual([len(plan[gpu]) for gpu in range(4)], [8] * 4)

        def fake_task(command, result_dir, env, task_id, seconds, deadline):
            smoke = "smoke" in result_dir.parts
            if not smoke:
                barrier.wait()
            return {
                "id": task_id, "status": "completed", "graded": True,
                "result": {"instance_id": task_id, "resolved": True},
                "recall_audit": {"valid": True, "nonempty_recalls": 0},
                "wiring_audit": {"valid": smoke},
            }

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch("kaggle_pkg.memory_isolated_runner.sys.platform", "linux"), \
                    patch("kaggle_pkg.memory_isolated_runner.run_task", side_effect=fake_task), \
                    contextlib.redirect_stdout(io.StringIO()):
                run_experiment(
                    root, {arm: root / arm for arm in ("N_none", "M_memory")},
                    root / "tasks", tasks, root / "snapshots", ["url"] * 4, [Mock() for _ in range(4)],
                    wiring_agent=root / "wiring", wiring_tasks=root / "fixture",
                    jobs_by_gpu=plan, rounds=2, cohort="paired_test",
                )
            summary = json.loads((root / "memory_summary.json").read_text())
            self.assertTrue(summary["complete"])
            self.assertEqual(summary["paired_task_rounds"], 16)
            self.assertEqual(summary["arms"]["M_memory"]["graded"], 16)
            self.assertTrue(summary["treatment_delivered"])
            self.assertFalse(summary["exploratory_score_signal"])

    def test_timeout_does_not_prevent_other_arm_and_is_not_scored(self):
        calls = []

        def fake_task(command, result_dir, env, task_id, seconds, deadline):
            smoke = "smoke" in result_dir.parts
            arm = result_dir.parts[-3]
            rnd = result_dir.parts[-2]
            calls.append((arm, rnd, task_id, seconds))
            timeout = arm == "M_memory" and rnd == "round_1" and task_id == "a"
            return {
                "id": task_id, "status": "task_timeout" if timeout else "completed",
                "graded": not timeout,
                "result": None if timeout else {"instance_id": task_id, "resolved": True},
                "recall_audit": {"valid": True, "nonempty_recalls": 0},
                "wiring_audit": {"valid": smoke}, "result_dir": str(result_dir),
            }

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            servers = [Mock() for _ in range(4)]
            with patch("kaggle_pkg.memory_isolated_runner.sys.platform", "linux"), \
                    patch("kaggle_pkg.memory_isolated_runner.run_task", side_effect=fake_task), \
                    contextlib.redirect_stdout(io.StringIO()):
                run_experiment(
                    root, {arm: root / arm for arm in ("N_none", "M_memory")},
                    root / "tasks", ["a", "b"], root / "snapshots", ["url"] * 4, servers,
                    wiring_agent=root / "wiring", wiring_tasks=root / "wiring_tasks",
                )
            summary = json.loads((root / "memory_summary.json").read_text())
            self.assertFalse(summary["complete"])
            self.assertEqual(summary["arms"]["M_memory"]["graded"], 7)
            self.assertEqual(summary["arms"]["M_memory"]["task_timeouts"], 1)
            self.assertEqual(summary["arms"]["N_none"]["graded"], 8)
            self.assertNotIn("exploratory_score_signal", summary)
            self.assertIn(("N_none", "round_1", "a", 2000), calls)
            self.assertTrue(all(call[3] == (240 if call[1] == "smoke" else 2000) for call in calls))
            self.assertEqual(len(json.loads((root / "memory_progress.json").read_text())["tasks"]), 17)
            for server in servers:
                server.stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
