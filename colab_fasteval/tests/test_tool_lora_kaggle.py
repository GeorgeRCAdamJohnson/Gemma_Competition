import ast
import contextlib
import io
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from collections import defaultdict
from types import SimpleNamespace

from kaggle_pkg._build_e4b_fixer_thinking import build
from kaggle_pkg.run_experiment import preflight, read_json
from kaggle_pkg.tool_lora_runner import (
    ADAPTER, EVIDENCE_ADAPTER, MODEL, REPAIR_DECISIONS_ROUNDS,
    audit_routing, audit_thinking_policy,
    logprob_effect, repair_decision_jobs, run,
    run_with_failure_stop,
    probe_context_window, run_paired_repeats, summarize, summarize_controls,
    seed_repeat_jobs, summarize_evidence_seed, summarize_repair_decisions, summarize_repeats,
    summarize_seed_repeats, verified_solve,
)


class ToolLoraKaggleTests(unittest.TestCase):
    def test_repeat_scheduler_starts_both_arms_together_on_one_gpu(self):
        reached = defaultdict(list)
        barriers = defaultdict(lambda: threading.Barrier(2, timeout=3))
        lock = threading.Lock()
        tasks = [f"task_{i}" for i in range(39)]

        def evaluate(gpu, task, arm, rnd):
            with lock:
                reached[rnd, task].append((gpu, arm))
                barrier = barriers[rnd, task]
            barrier.wait()

        run_paired_repeats(tasks, 16, evaluate, time.monotonic() + 10)
        self.assertEqual(len(reached), 624)
        self.assertEqual({gpu for pair in reached.values() for gpu, _ in pair}, set(range(4)))
        for pair in reached.values():
            self.assertEqual(len({gpu for gpu, _ in pair}), 1)
            self.assertCountEqual([arm for _, arm in pair], ["base", "adapter"])
        run_paired_repeats(tasks, 16, lambda *args: self.fail("dispatched after deadline"),
                           time.monotonic() - 1)

    def test_repeat_summary_requires_coverage_and_counts_only_verified_solves(self):
        def record(task, arm, rnd, *, solved, status="completed", error=None):
            return {"id": task, "arm": arm, "round": rnd, "status": status, "real_grade": True,
                    "result": {"resolved": solved, "test_exit_code": 0 if solved else 1, "error": error},
                    "routing": {"fixer_expected_model_observed": True,
                                "fixer_adapter_observed": arm == "adapter", "violations": []}}

        ids = list("abcdefgh")
        records = [record(task, arm, rnd, solved=arm == "adapter")
                   for task in ids for rnd in range(1, 3) for arm in ("base", "adapter")]
        summary = summarize_repeats(ids, records, 2)
        self.assertTrue(summary["complete"])
        self.assertTrue(summary["positive_signal"])
        self.assertEqual(summary["clean_grade_pairs"]["adapter_only"], 16)
        self.assertEqual(summary["gain_per_round"], 8)
        records[-1] = record("h", "adapter", 2, solved=True, error="ContextWindowExceededError")
        summary = summarize_repeats(ids, records, 2)
        self.assertEqual(summary["totals"]["adapter"]["overflows"], 1)
        self.assertEqual(summary["totals"]["adapter"]["verified_solves"], 15)
        self.assertEqual(summary["clean_grade_pairs"]["adapter_only"], 15)
        for sample in (records[:-1], [*records[:-1], record("h", "adapter", 2, solved=False,
                                                           status="evaluation_deadline")]):
            summary = summarize_repeats(ids, sample, 2)
            self.assertFalse(summary["complete"])
            self.assertFalse(summary["positive_signal"])
            self.assertIsNone(summary["one_sided_task_cluster_p"])

    def test_thinking_summary_requires_the_same_adapter_for_both_policies(self):
        control, treatment = "think4096", "think2048"
        route = {"fixer_expected_model_observed": True,
                 "fixer_adapter_observed": True, "violations": []}
        records = [
            {"id": "rich_1", "round": 1, "arm": arm, "status": "completed", "real_grade": True,
             "routing": dict(route), "result": {"resolved": True, "test_exit_code": 0}}
            for arm in (control, treatment)
        ]
        summary = summarize_repeats(["rich_1"], records, 1, thinking_budget=2048)
        self.assertEqual(summary["clean_grade_pairs"]["both_solved"], 1)
        self.assertEqual(summary["repositories"]["rich"][control]["verified_solves"], 1)
        records[1]["routing"]["fixer_adapter_observed"] = False
        summary = summarize_repeats(["rich_1"], records, 1, thinking_budget=2048)
        self.assertEqual(summary["totals"][treatment]["valid_grades"], 0)
        self.assertEqual(summary["totals"][treatment]["verified_solves"], 0)
        self.assertEqual(sum(summary["clean_grade_pairs"].values()), 0)

    def test_thinking_gate_rejects_a_verifier_or_output_change(self):
        def child(name, budget, output=5000):
            body = {"chat_template_kwargs": {"enable_thinking": budget > 0}}
            if budget:
                body["thinking_token_budget"] = budget
            return SimpleNamespace(
                name=name, model=SimpleNamespace(_additional_args={"extra_body": body}),
                generate_content_config=SimpleNamespace(max_output_tokens=output),
            )

        compiled = SimpleNamespace(sub_agents=[child("fixer", 0), child("verifier", 4096)])
        self.assertIs(audit_thinking_policy(compiled, 0)["fixer"]["enable_thinking"], False)
        compiled.sub_agents[1] = child("verifier", 0)
        with self.assertRaisesRegex(RuntimeError, r"verifier"):
            audit_thinking_policy(compiled, 0)
        compiled.sub_agents = [child("fixer", 0, output=2048), child("verifier", 4096)]
        with self.assertRaisesRegex(RuntimeError, r"fixer"):
            audit_thinking_policy(compiled, 0)

    def test_registered_thinking_parameters_reach_the_notebook_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "1-5 rounds"):
                build(rounds=20, treatment_budget=2048, output_root=output_root)
            with self.assertRaisesRegex(ValueError, "budget"):
                build(rounds=2, treatment_budget=4096, output_root=output_root)
            self.assertEqual(list(output_root.iterdir()), [])
            package = build(rounds=2, treatment_budget=1024, output_root=output_root)
            metadata, registration = preflight(package, for_launch=True)
            notebook = read_json(package / metadata["code_file"])

        invocation = ast.parse("".join(notebook["cells"][4]["source"])).body[-1].value
        literals = {kw.arg: kw.value.value for kw in invocation.keywords
                    if isinstance(kw.value, ast.Constant)}
        self.assertEqual(literals, {"rounds": 2, "thinking_budget": 1024})
        self.assertEqual(registration["fixer_thinking_budgets"], {"think4096": 4096, "think1024": 1024})
        self.assertEqual(registration["criteria"]["expected_executions"], 80)
        self.assertEqual(registration["round_labels"], [1, 2])

    def test_native_window_gate_probes_the_registered_capacity_without_truncation(self):
        for context in (65536, 131072):
            advertised = {"data": [{"id": MODEL, "max_model_len": context}]}
            response = {"model": ADAPTER, "usage": {
                "prompt_tokens": context - 8, "completion_tokens": 8}}
            with self.subTest(context=context), patch(
                    "kaggle_pkg.tool_lora_runner.request",
                    side_effect=[advertised, response]) as request, patch(
                    "kaggle_pkg.tool_lora_runner.save") as save:
                self.assertEqual(probe_context_window("server", 42, context, "receipt"), response)
                body = request.call_args.args[2]
                self.assertEqual(len(body["prompt"]) + body["max_tokens"], context)
                save.assert_called_once_with("receipt", response)
            for bad in ({"model": ADAPTER, "usage": {"prompt_tokens": context - 9, "completion_tokens": 8}},
                        {"model": ADAPTER, "usage": {"prompt_tokens": context - 8, "completion_tokens": 0}}):
                with patch("kaggle_pkg.tool_lora_runner.request",
                           side_effect=[advertised, bad]), patch("kaggle_pkg.tool_lora_runner.save"):
                    with self.assertRaisesRegex(RuntimeError, "Full-window"):
                        probe_context_window("server", 42, context, "receipt")
        with patch("kaggle_pkg.tool_lora_runner.request", return_value={
                "data": [{"id": MODEL, "max_model_len": 65536}]}) as request:
            with self.assertRaisesRegex(RuntimeError, "131072"):
                probe_context_window("server", 42, 131072, "receipt")
            self.assertEqual(request.call_count, 1)

    def test_effect_requires_reproducibility_and_nonzero_change(self):
        def response(model, value):
            return {"model": model, "choices": [{"logprobs": {"top_logprobs": [{"code": value}]}}]}
        base = response(MODEL, -0.5)
        on = response(ADAPTER, -0.4)
        self.assertAlmostEqual(logprob_effect([base, base, on, on])[
            "max_shared_token_logprob_delta"], 0.1)
        for values in ([base, base, base, base], [base, on, on, on]):
            with self.assertRaises(ValueError):
                logprob_effect(values)

    def test_trace_routes_and_missing_grades_cannot_look_complete(self):
        def trace(author, model):
            return {"steps": [{"source": "agent", "model_name": model, "extra": {"author": author}}]}
        good = audit_routing(trace("fixer", ADAPTER))
        self.assertTrue(good["fixer_adapter_observed"])
        self.assertFalse(audit_routing(trace("fixer", MODEL))["fixer_adapter_observed"])
        self.assertTrue(audit_routing(trace("verifier", ADAPTER))["violations"])
        record = {"id": "one", "real_grade": True, "routing": good, "status": "completed",
                  "result": {"resolved": False, "error": None}}
        self.assertFalse(summarize(["one", "two"], [record])["complete"])
        self.assertTrue(summarize(["one"], [record])["complete"])
        record["real_grade"] = False
        self.assertFalse(summarize(["one"], [record])["complete"])
        with self.assertRaises(ValueError):
            summarize(["one"], [record, record])
        record.update(real_grade=True, trace_error="Invalid trace: cancelled while writing")
        self.assertIn("Invalid trace", summarize(["one"], [record])["errors"]["one"]["trace_error"])

    def test_seed_diagnostic_requires_one_or_nine_adapter_only_rounds_on_39_unique_ids(self):
        ids = [f"task_{i}" for i in range(39)]
        for task_ids, rounds, control, repeat in (
            (ids[:-1], 1, None, False), (ids[:-1] + [ids[0]], 1, None, False),
            (ids, 2, None, False), (ids, 1, "base", False), (ids, 16, "base", True),
        ):
            with self.subTest(rounds=rounds, control=control, repeat=repeat, tasks=len(task_ids)):
                with self.assertRaisesRegex(ValueError, "one or nine adapter-only passes"):
                    run(None, None, None, task_ids, None, None, None, None,
                        control_agent=control, rounds=rounds, repeat_benchmark=repeat, evidence_seed=True)

    def test_seed_repeats_cover_rounds_two_through_ten_with_frozen_lane_assignment(self):
        ids = [f"task_{i}" for i in range(39)]
        jobs = [job for gpu in range(4) for job in seed_repeat_jobs(ids, gpu)]
        self.assertCountEqual(jobs, [(task, "adapter", rnd)
                                    for rnd in range(2, 11) for task in ids])
        for gpu in range(4):
            per_lane = list(seed_repeat_jobs(ids, gpu))
            self.assertEqual([task for task, _, rnd in per_lane if rnd == 2], ids[gpu::4])
            self.assertEqual([rnd for _, _, rnd in per_lane], sorted(rnd for _, _, rnd in per_lane))

    def test_seed_repeat_summary_does_not_count_deadline_skips_as_attempts(self):
        solved = {"id": "one", "arm": "adapter", "round": 2, "status": "completed", "real_grade": True,
                  "result": {"resolved": True, "test_exit_code": 0, "error": None},
                  "routing": {"fixer_adapter_observed": True, "violations": []}}
        skipped = {**solved, "round": 3, "status": "not_started_deadline", "real_grade": False}
        summary = summarize_seed_repeats(["one"], [solved, skipped])
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["attempted"], 1)
        self.assertEqual(summary["verified_solves"], 1)
        self.assertEqual(summary["rounds"][3]["missing_task_ids"], ["one"])
        with self.assertRaises(ValueError):
            summarize_seed_repeats(["one"], [solved, solved])

    def test_repair_decisions_schedule_five_rounds_over_39_tasks(self):
        ids = [f"task_{i}" for i in range(39)]
        jobs = [job for gpu in range(4) for job in repair_decision_jobs(ids, gpu)]
        self.assertEqual(REPAIR_DECISIONS_ROUNDS, 5)
        self.assertEqual(len(jobs), 195)
        self.assertEqual(len({(task, rnd) for task, _, rnd in jobs}), 195)
        self.assertEqual({rnd for _, _, rnd in jobs}, set(range(1, 6)))
        self.assertTrue(all(arm == "adapter" for _, arm, _ in jobs))
        for gpu in range(4):
            per_lane = list(repair_decision_jobs(ids, gpu))
            self.assertEqual([task for task, _, rnd in per_lane if rnd == 1], ids[gpu::4])
            self.assertEqual([rnd for _, _, rnd in per_lane], sorted(rnd for _, _, rnd in per_lane))

    def test_repair_decisions_partial_summary_keeps_round_gaps_explicit(self):
        ids = [f"task_{i}" for i in range(39)]

        def record(task, rnd):
            return {
                "id": task, "arm": "adapter", "round": rnd, "status": "completed",
                "real_grade": True,
                "result": {"resolved": task == ids[0], "test_exit_code": 0 if task == ids[0] else 1},
                "routing": {"fixer_adapter_observed": True, "violations": []},
            }

        records = [record(task, 1) for task in ids] + [record(ids[0], 2)]
        summary = summarize_repair_decisions(ids, records)
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["expected_executions"], 195)
        self.assertEqual(summary["recorded"], 40)
        self.assertEqual(summary["attempted"], 40)
        self.assertEqual(summary["rounds"][1]["verified_solves"], 1)
        self.assertEqual(summary["rounds"][2]["missing_task_ids"], sorted(ids[1:]))
        self.assertEqual(summary["rounds"][3]["missing_task_ids"], sorted(ids))
        with self.assertRaises(ValueError):
            summarize_repair_decisions(ids, records + records[:1])

    def test_repair_decisions_second_batch_has_distinct_rounds_and_partial_summary(self):
        ids = [f"task_{i}" for i in range(39)]
        jobs = [job for gpu in range(4) for job in repair_decision_jobs(ids, gpu, 6)]
        self.assertEqual(len(jobs), 195)
        self.assertEqual({(rnd, task) for task, _, rnd in jobs},
                         {(rnd, task) for rnd in range(6, 11) for task in ids})
        record = {"id": ids[0], "arm": "adapter", "round": 6, "status": "completed",
                  "real_grade": True,
                  "result": {"resolved": True, "test_exit_code": 0, "error": None},
                  "routing": {"fixer_adapter_observed": True, "violations": []}}
        summary = summarize_repair_decisions(ids, [record], 6)
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["expected_executions"], 195)
        self.assertEqual(summary["rounds"][6]["verified_solves"], 1)
        self.assertEqual(summary["rounds"][10]["missing_task_ids"], sorted(ids))
        with self.assertRaises(ValueError):
            summarize_repair_decisions(ids, [{**record, "round": 1}], 6)

    def test_seed_reports_verified_solves_only_with_observed_seed_routing(self):
        def trace(model):
            return {"steps": [{"source": "agent", "model_name": model,
                               "extra": {"author": "fixer"}}]}

        def record(task, model):
            return {"id": task, "real_grade": True, "status": "completed",
                    "result": {"resolved": True, "test_exit_code": 0, "error": None},
                    "routing": audit_routing(trace(model), fixer_model=EVIDENCE_ADAPTER,
                                             adapter_name=EVIDENCE_ADAPTER)}

        result = summarize_evidence_seed(["good", "wrong"], [
            record("good", EVIDENCE_ADAPTER), record("wrong", ADAPTER),
        ])
        self.assertEqual(result["resolved_among_graded"], 2)
        self.assertEqual(result["verified_solve_ids"], ["good"])
        self.assertEqual(result["routing_violations"], ["wrong"])
        self.assertFalse(result["complete"])

    def test_positive_controls_require_both_arms_each_round_and_audit_base_routing(self):
        trace = {"steps": [{"source": "agent", "model_name": MODEL, "extra": {"author": "fixer"}}]}
        routing = audit_routing(trace, fixer_model=MODEL)
        self.assertTrue(routing["fixer_expected_model_observed"])
        self.assertFalse(routing["fixer_adapter_observed"])
        records = [{"id": "one", "arm": arm, "round": rnd, "real_grade": True,
                    "routing": audit_routing({"steps": [{"source": "agent",
                        "model_name": MODEL if arm == "base" else ADAPTER,
                        "extra": {"author": "fixer"}}]},
                        fixer_model=MODEL if arm == "base" else ADAPTER),
                    "status": "completed",
                    "result": {"resolved": arm == "base", "error": None}}
                   for arm in ("base", "adapter") for rnd in (1, 2)]
        summary = summarize_controls(["one"], records, 2)
        self.assertTrue(summary["complete"])
        self.assertTrue(summary["routing_verified"])
        self.assertEqual((summary["base_resolved"], summary["adapter_resolved"]), (2, 0))
        self.assertFalse(summarize_controls(["one"], records[:-1], 2)["complete"])
        with self.assertRaises(ValueError):
            summarize_controls(["one"], records + records[:1], 2)

    def test_failure_streak_resets_only_on_a_verified_solve(self):
        def result(resolved=False):
            return {"status": "completed", "real_grade": True,
                    "result": {"resolved": resolved, "test_exit_code": 0 if resolved else 1},
                    "routing": {"fixer_adapter_observed": True, "violations": []}}

        rows = [result() for _ in range(9)] + [result(True)] + [result() for _ in range(10)]
        rows[10] = result(True)
        rows[10]["result"]["error"] = "ContextWindowExceededError"
        self.assertFalse(verified_solve(rows[10]))
        for field in ("real_grade", "routing"):
            broken = result(True)
            broken[field] = False if field == "real_grade" else {"fixer_adapter_observed": False}
            self.assertFalse(verified_solve(broken))
        started = []

        def evaluate(gpu, task, event):
            started.append(task)
            row = rows[len(started) - 1]
            return dict(row, id=task)

        with contextlib.redirect_stdout(io.StringIO()):
            records, stop = run_with_failure_stop(
                [str(index) for index in range(22)], evaluate, lambda records, stop: None, workers=1)
        self.assertEqual(len(started), 20)
        self.assertEqual(len(records), 20)
        self.assertEqual(stop["trigger_task"], "19")
        self.assertEqual(stop["consecutive_failures"], 10)
        self.assertEqual(sum(verified_solve(row) for row in records), 1)

    def test_failure_stop_cancels_active_lanes_and_leaves_unstarted_tasks(self):
        barrier = threading.Barrier(4, timeout=5)
        started = []

        def evaluate(gpu, task, event):
            started.append(task)
            barrier.wait()
            if gpu != 0:
                self.assertTrue(event.wait(timeout=5))
            return {"id": task, "status": "completed" if gpu == 0 else "cancelled_failure_streak",
                    "real_grade": False, "result": None}

        snapshots = []
        with contextlib.redirect_stdout(io.StringIO()):
            records, stop = run_with_failure_stop(
                list("abcdefghijklmnopqrstuv"), evaluate,
                lambda rows, state: snapshots.append(state["triggered"]), limit=1)
        self.assertEqual(len(started), 4)
        self.assertEqual(len(records), 4)
        self.assertTrue(stop["triggered"])
        self.assertEqual(stop["consecutive_failures"], 1)
        self.assertEqual(len(stop["completion_order"]), 1)
        self.assertTrue(all(snapshots))
        self.assertEqual(sum(record["after_stop"] for record in records), 3)

    def test_expired_budget_does_not_invent_task_failures(self):
        def must_not_run(gpu, task, event):
            self.fail("An expired evaluation must not dispatch another task")
        records, stop = run_with_failure_stop(
            list("abcdefghijklmnopqrstuv"), must_not_run, lambda records, stop: None,
            deadline=time.monotonic() - 1)
        self.assertEqual(records, [])
        self.assertFalse(stop["triggered"])
        self.assertEqual(stop["consecutive_failures"], 0)
        records, stop = run_with_failure_stop(
            ["deadline_race"],
            lambda gpu, task, event: {"id": task, "status": "not_started_deadline"},
            lambda records, stop: None, workers=1)
        self.assertEqual(len(records), 1)
        self.assertEqual(stop["completion_order"], [])
        self.assertEqual(stop["consecutive_failures"], 0)


if __name__ == "__main__":
    unittest.main()
