"""Kaggle memory experiment runner; executed after verified staging/server cells."""
import concurrent.futures
import difflib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading
import time


TASK_LIMITS = {"max-tool-calls": 80, "max-time-minutes": 30, "max-turns": 200}
SMOKE_SECONDS = 240
WIRING_TASK_ID = "fastapi_14492"
WIRING_BEFORE = "The MIT License (MIT)"
WIRING_AFTER = "The MIT License (MIT) [memory-wiring-probe]"
WIRING_CHECK_COMMAND = "python3 -c " + shlex.quote(
    "from pathlib import Path; "
    f"assert Path('LICENSE').read_text(encoding='utf-8').splitlines()[0] == {WIRING_AFTER!r}; "
    "print('WIRING_ASSERT_OK')"
)
WIRING_PROMPT = (
    "This is a synthetic TOOL-WIRING check, not a repository bug-fixing task.\n"
    "{problem_description}\n"
    "Follow this short sequence; do not search or investigate the repository:\n"
    '1. FIRST invoke run_skill_script with {"skill_name":"task-memory",'
    '"file_path":"scripts/memory.py","args":{"action":"recall"}}.\n'
    f"2. Invoke edit_file on LICENSE, replacing only {WIRING_BEFORE!r} with {WIRING_AFTER!r}. "
    "Leave the rest of the file unchanged. Do not edit any other file.\n"
    "3. Invoke run_command with this exact command: " + WIRING_CHECK_COMMAND + "\n"
    '4. Invoke run_skill_script with {"skill_name":"task-memory",'
    '"file_path":"scripts/memory.py","args":{"action":"note",'
    '"note":"Contract: wiring marker on LICENSE first line only. Change: marker added. '
    'Check: WIRING_ASSERT_OK from the requested command."}}.\n'
    "5. Reply DONE: wiring edit checked. The verifier then runs the gate and submits.\n"
    "If a verifier asks RETRY, recall FIRST, inspect the reported failure, and do not "
    "invent a different repository task. Never change tests or runner config.\n"
)


def wiring_task(template):
    """Borrow only a snapshot identity; replace the task and its grading oracle."""
    test = (
        "from pathlib import Path\n"
        "import subprocess\n\n"
        "def test_memory_wiring_probe():\n"
        "    original = subprocess.check_output(['git', 'show', 'HEAD:LICENSE'], text=True)\n"
        "    _, rest = original.split('\\n', 1)\n"
        f"    assert Path('LICENSE').read_text(encoding='utf-8') == {WIRING_AFTER!r} + '\\n' + rest\n"
    )
    patch = "".join(difflib.unified_diff(
        (WIRING_BEFORE + "\n\n").splitlines(keepends=True),
        (WIRING_AFTER + "\n\n").splitlines(keepends=True),
        fromfile="a/LICENSE", tofile="b/LICENSE",
    ))
    test_patch = "".join(difflib.unified_diff(
        [], test.splitlines(keepends=True), fromfile="/dev/null",
        tofile="b/test_memory_wiring_probe.py",
    ))
    result = dict(template)
    result.update({
        "instance_id": WIRING_TASK_ID, "repo": template["repo"],
        "base_commit": template["base_commit"],
        "problem_statement": (
            "Synthetic wiring fixture ONLY. In LICENSE replace its first line "
            f"{WIRING_BEFORE!r} with {WIRING_AFTER!r}; preserve all remaining bytes. "
            "This is NOT a requested license change or a benchmark score."
        ),
        "hints_text": "", "patch": "diff --git a/LICENSE b/LICENSE\n" + patch,
        "test_patch": ("diff --git a/test_memory_wiring_probe.py b/test_memory_wiring_probe.py\n"
                       "new file mode 100644\n" + test_patch),
    })
    return result


def call_arguments(call):
    args = call.get("arguments", {})
    if isinstance(args, str):
        args = json.loads(args)
    if not isinstance(args, dict):
        raise ValueError("Trace tool arguments must be a JSON object")
    return args


def decoded_objects(value, depth=0):
    if depth > 5:
        return
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return
        yield from decoded_objects(parsed, depth + 1)
    elif isinstance(value, dict):
        yield value
        for key in ("content", "stdout"):
            if key in value:
                yield from decoded_objects(value[key], depth + 1)


def audit_trace(trace):
    invocations = recalls = payloads = first_recalls = 0
    nonempty = patch_reads = notes = 0
    previous_author = None
    for step in trace.get("steps", []):
        for call in step.get("tool_calls", []):
            author = call.get("extra", {}).get("author")
            args = call_arguments(call)
            options = args.get("args", {})
            is_recall = (
                call.get("function_name") == "run_skill_script"
                and args.get("skill_name") == "task-memory"
                and args.get("file_path") == "scripts/memory.py"
                and isinstance(options, dict) and options.get("action") == "recall"
            )
            if author == "fixer":
                if previous_author != "fixer":
                    invocations += 1
                    first_recalls += int(is_recall)
                if is_recall:
                    recalls += 1
                    responses = [
                        obj for obj in decoded_objects(step.get("observation", {}))
                        if {"current_fingerprint", "candidate_count", "latest_candidates"} <= obj.keys()
                    ]
                    payloads += int(bool(responses))
                    nonempty += int(any(obj["candidate_count"] > 0 for obj in responses))
                if (call.get("function_name") == "run_skill_script"
                        and args.get("skill_name") == "task-memory" and isinstance(options, dict)):
                    patch_reads += int(options.get("action") == "show" or "candidate" in options)
                    notes += int(options.get("action") == "note" or "note" in options)
            previous_author = author
    return {
        "invocations": invocations, "first_recalls": first_recalls,
        "recall_calls": recalls, "recall_payloads": payloads,
        "nonempty_recalls": nonempty, "patch_reads": patch_reads, "note_calls": notes,
        "valid": invocations > 0 and first_recalls == invocations and payloads >= invocations,
    }


def audit_wiring(trace):
    positions = {}
    submissions = 0
    index = 0
    for step in trace.get("steps", []):
        outputs = [
            obj["stdout"] for obj in decoded_objects(step.get("observation", {}))
            if isinstance(obj.get("stdout"), str)
        ]
        stdout = "\n".join(outputs)
        for call in step.get("tool_calls", []):
            name, args = call.get("function_name"), call_arguments(call)
            author = call.get("extra", {}).get("author")
            options = args.get("args", {})
            if author == "fixer":
                if name == "edit_file" and args.get("filepath") == "LICENSE":
                    positions.setdefault("edit", index)
                if (name == "run_command" and args.get("command") == WIRING_CHECK_COMMAND
                        and "WIRING_ASSERT_OK" in stdout):
                    positions.setdefault("check", index)
                if (name == "run_skill_script" and args.get("skill_name") == "task-memory"
                        and "TASK_MEMORY: saved unverified agent note" in stdout):
                    positions.setdefault("note", index)
            if author == "verifier":
                if (name == "run_skill_script" and args.get("skill_name") == "submit-gate"
                        and args.get("file_path") == "scripts/check.py"
                        and any(text.startswith("ACCEPTED") and "Call submit_patch now" in text
                                for text in outputs)):
                    positions.setdefault("gate", index)
                if name == "submit_patch":
                    submissions += 1
                    positions.setdefault("submit", index)
            index += 1
    required = ("edit", "check", "note", "gate", "submit")
    ordered = all(key in positions for key in required) and all(
        positions[first] < positions[second] for first, second in zip(required, required[1:])
    )
    return {
        "valid": audit_trace(trace)["valid"] and ordered and submissions == 1,
        "observed": list(positions), "missing": [key for key in required if key not in positions],
        "ordered": ordered, "submit_calls": submissions,
    }


def run_experiment(work, agent_dirs, task_file, task_ids, snapshots, base_urls, servers,
                   *, wiring_agent, wiring_tasks):
    output = work / "memory_results"
    output.mkdir(exist_ok=False)
    progress = work / "memory_progress.json"
    records = []
    lock = threading.Lock()
    deadline = time.monotonic() + 2700

    def run_pass(gpu, round_number, arm, ids, timeout):
        result_dir = output / arm / ("smoke" if round_number == 0 else f"round_{round_number}")
        result_dir.mkdir(parents=True, exist_ok=False)
        command = [
            sys.executable, "-m", "swegemma", "eval",
            "--tasks", str(wiring_tasks if round_number == 0 else task_file),
            "--snapshots-dir", str(snapshots),
            "--results-dir", str(result_dir),
            "--submission-dir", str(wiring_agent if round_number == 0 else agent_dirs[arm]),
            "--sandbox", "subprocess", "--concurrency", "1" if round_number == 0 else "8",
            "--display", "quiet",
        ]
        for option, value in TASK_LIMITS.items():
            command += [f"--{option}", str(value)]
        for task in ids:
            command += ["--task-id", task]
        print("PASS_START", gpu, round_number, arm, flush=True)
        start = time.monotonic()
        with (result_dir / "eval_stdout.txt").open("w") as stdout, (result_dir / "eval_stderr.txt").open("w") as stderr:
            try:
                process = subprocess.run(
                    command, env=dict(os.environ, OPENAI_BASE_URL=base_urls[gpu], OPENAI_API_KEY="EMPTY"),
                    stdout=stdout, stderr=stderr, timeout=timeout,
                )
                rc = process.returncode
            except subprocess.TimeoutExpired:
                rc = 124
        results = result_dir / "task_results.jsonl"
        rows = [json.loads(line) for line in results.read_text().splitlines() if line.strip()] if results.exists() else []
        complete = rc == 0 and len(rows) == len(ids) and {r["instance_id"] for r in rows} == set(ids)
        traces = {
            path.stem.removeprefix("trace_"): json.loads(path.read_text())
            for path in (result_dir / "traces").glob("trace_*.json")
        }
        audits = {task: audit_trace(trace) for task, trace in traces.items()}
        record = {
            "gpu": gpu, "round": round_number, "arm": arm, "rc": rc, "complete": complete,
            "kind": "synthetic_wiring" if round_number == 0 else "main",
            "timed_out": rc == 124,
            "seconds": round(time.monotonic() - start), "n": len(rows),
            "solved": sum(bool(r.get("resolved")) for r in rows) if rows else None,
            "scoring_status": "unavailable" if not rows else "complete" if complete else "partial",
            "errors": {r["instance_id"]: str(r.get("error")) for r in rows if r.get("error")},
            "rows": [{"id": r["instance_id"], "resolved": bool(r.get("resolved"))} for r in rows],
            "recall_audits": audits,
            "recall_audit_status": (
                "unavailable" if not audits else "complete" if set(audits) == set(ids) else "partial"
            ),
            "missing_trace_tasks": sorted(set(ids) - set(audits)),
            "wiring_audits": {task: audit_wiring(trace) for task, trace in traces.items()}
            if round_number == 0 else {},
            "recall_valid_tasks": sum(a["valid"] for a in audits.values()),
            "fixer_invocations": sum(a["invocations"] for a in audits.values()) if audits else None,
            "first_recalls": sum(a["first_recalls"] for a in audits.values()) if audits else None,
            "recall_payloads": sum(a["recall_payloads"] for a in audits.values()) if audits else None,
        }
        with lock:
            records.append(record)
            pending = progress.with_suffix(".tmp")
            pending.write_text(json.dumps({"cohort": "kaggle_memory_20261114", "passes": records}, indent=2))
            pending.replace(progress)
        print("PASS_END", {k: v for k, v in record.items() if k not in {"rows", "errors", "recall_audits"}}, flush=True)
        return record

    def node(gpu):
        round_number = gpu + 1
        order = ["M_memory", "N_none"] if round_number % 2 else ["N_none", "M_memory"]
        for arm in order:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("evaluation deadline reached")
            record = run_pass(gpu, round_number, arm, task_ids, min(1800, remaining))
            if not record["complete"]:
                raise RuntimeError(f"Incomplete pass: GPU {gpu}, round {round_number}, {arm}; outputs preserved")

    try:
        smoke = run_pass(0, 0, "M_memory", [WIRING_TASK_ID], SMOKE_SECONDS)
        if not smoke["complete"]:
            raise RuntimeError("Memory smoke incomplete; inspect preserved smoke trace/stderr")
        if smoke["recall_valid_tasks"] != 1:
            raise RuntimeError("Memory recall compliance failed: " + json.dumps(smoke["recall_audits"]))
        if smoke["solved"] != 1 or not smoke["wiring_audits"].get(WIRING_TASK_ID, {}).get("valid"):
            raise RuntimeError("Synthetic end-to-end wiring failed: " + json.dumps(smoke["wiring_audits"]))
        print("WIRING_SMOKE_OK; synthetic fixture only, NOT a benchmark score or main-policy test", flush=True)
        deadline = time.monotonic() + 2850
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(node, gpu) for gpu in range(4)]
            for future in concurrent.futures.as_completed(futures):
                future.result()
        measured = [r for r in records if r["round"] > 0]
        expected = {(rnd, arm) for rnd in range(1, 5) for arm in agent_dirs}
        if {(r["round"], r["arm"]) for r in measured} != expected:
            raise RuntimeError("Missing registered passes")
        totals = {arm: sum(r["solved"] for r in measured if r["arm"] == arm) for arm in agent_dirs}
        wins = sum(
            next(r["solved"] for r in measured if r["round"] == rnd and r["arm"] == "M_memory")
            > next(r["solved"] for r in measured if r["round"] == rnd and r["arm"] == "N_none")
            for rnd in range(1, 5)
        )
        delivery = {
            arm: sum(r["recall_valid_tasks"] for r in measured if r["arm"] == arm)
            for arm in agent_dirs
        }
        control_nonempty = sum(
            audit["nonempty_recalls"] for record in measured if record["arm"] == "N_none"
            for audit in record["recall_audits"].values()
        )
        summary = {
            "complete": True, "totals_out_of_104": totals, "memory_round_wins": wins,
            "comparison": "same prompts/tools/gate; saved evidence present vs withheld",
            "recall_valid_tasks_out_of_104": delivery["M_memory"],
            "delivery_by_arm_out_of_104": delivery,
            "control_nonempty_recalls": control_nonempty,
            "exploratory_score_signal": wins >= 3 and totals["M_memory"] - totals["N_none"] >= 4,
            "treatment_delivered": all(value >= 99 for value in delivery.values()) and control_nonempty == 0,
            "warning": "Familiar development tasks, four exploratory pairs; not significance or leaderboard prediction.",
        }
        (work / "memory_summary.json").write_text(json.dumps(summary, indent=2))
        print("ALL_4_PAIRED_ROUNDS_COMPLETE", summary, flush=True)
    finally:
        for server in servers:
            server.stop()
