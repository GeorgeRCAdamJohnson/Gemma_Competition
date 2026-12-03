"""Per-task isolation for the task-memory experiment on Linux."""
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time

from kaggle_pkg.memory_runner import SMOKE_SECONDS, TASK_LIMITS, WIRING_TASK_ID, audit_trace, audit_wiring


TASK_SECONDS = 2000
EVALUATION_SECONDS = 2850
CONCURRENCY = 8


def paired_plan(task_ids):
    if len(task_ids) != 8 or len(set(task_ids)) != 8:
        raise ValueError("The paired pilot requires eight distinct tasks")
    plan = {gpu: [] for gpu in range(4)}
    for index, task in enumerate(task_ids):
        for rnd in range(1, 3):
            for arm_index, arm in enumerate(("M_memory", "N_none")):
                gpu = (index + rnd - 1 + 2 * arm_index) % 4
                plan[gpu].append((rnd, arm, task))
    return plan


def proc_stat(pid):
    """Return state, parent PID and start ticks, or None if the process exited."""
    try:
        text = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return None
    fields = text[text.rfind(")") + 2:].split()
    return fields[0], int(fields[1]), int(fields[19])


def signal_if_same(pid, start_ticks, sig):
    current = proc_stat(pid)
    if current is None or current[2] != start_ticks:
        return False
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        return False
    return True


def stop_task_tree(process, root_start):
    """Freeze and kill only this evaluator and its descendants, including new sessions."""
    if sys.platform != "linux":
        raise RuntimeError("Per-task process isolation requires Linux /proc")
    root = proc_stat(process.pid)
    if root is None or root[2] != root_start:
        process.wait()
        return
    pending = [(process.pid, root_start)]
    frozen = []
    try:
        while pending:
            pid, started = pending.pop()
            if not signal_if_same(pid, started, signal.SIGSTOP):
                continue
            frozen.append((pid, started))
            until = time.monotonic() + 2
            while True:
                current = proc_stat(pid)
                if current is None or current[2] != started:
                    break
                if current[0] in ("T", "t", "Z"):
                    for entry in Path("/proc").iterdir():
                        if entry.name.isdigit():
                            child = proc_stat(int(entry.name))
                            if child is not None and child[1] == pid:
                                pending.append((int(entry.name), child[2]))
                    break
                if time.monotonic() >= until:
                    raise RuntimeError(f"Could not freeze evaluator descendant {pid}")
                time.sleep(0.01)
    finally:
        for pid, started in reversed(frozen):
            signal_if_same(pid, started, signal.SIGKILL)
        process.wait(timeout=10)


def run_task(command, result_dir, env, task_id, seconds, deadline, *, cancel_event=None):
    """Run one evaluation; a wall timeout cannot terminate another task."""
    if cancel_event is not None and cancel_event.is_set():
        return {"id": task_id, "status": "not_started_cancelled", "graded": False}
    if time.monotonic() >= deadline:
        return {"id": task_id, "status": "not_started_deadline", "graded": False}
    result_dir.mkdir(parents=True, exist_ok=False)
    # Workspaces go on /tmp, like the official subprocess sandbox in the competition's Getting Started notebook.
    # /kaggle/working is a freshly formatted ext4 disk per session whose directory order differs between machines,
    # which changed what `grep -r` shows inside the 5,000-char tool window (GEMMA_EXPERIMENT_LOG.md, 2026-11-25
    # filesystem-order probe). /tmp's order is the same on every machine. Override with SANDBOX_TMP_ROOT.
    sandbox_root = Path(os.environ.get("SANDBOX_TMP_ROOT", "/tmp"))
    sandbox_root.mkdir(parents=True, exist_ok=True)
    tmp = sandbox_root / f"sandbox_{result_dir.parent.name}_{result_dir.name}_{os.getpid()}_{time.monotonic_ns()}"
    tmp.mkdir()
    (result_dir / "sandbox_location.txt").write_text(str(tmp) + "\n", encoding="utf-8")
    start = time.monotonic()
    status = "completed"
    with (result_dir / "eval_stdout.txt").open("w") as stdout, (result_dir / "eval_stderr.txt").open("w") as stderr:
        process = subprocess.Popen(
            command, env=dict(env, TMPDIR=str(tmp)), stdout=stdout, stderr=stderr,
            start_new_session=True,
        )
        identity = proc_stat(process.pid)
        if identity is None and process.poll() is None:
            process.kill()
            process.wait()
            raise RuntimeError(f"Cannot identify evaluator process {process.pid}")
        root_start = identity[2] if identity is not None else -1
        try:
            while process.poll() is None:
                now = time.monotonic()
                if cancel_event is not None and cancel_event.is_set():
                    status = "cancelled_failure_streak"
                    stop_task_tree(process, root_start)
                    break
                if now >= start + seconds:
                    status = "task_timeout"
                    stop_task_tree(process, root_start)
                    break
                if now >= deadline:
                    status = "evaluation_deadline"
                    stop_task_tree(process, root_start)
                    break
                time.sleep(min(0.2, start + seconds - now, deadline - now))
        finally:
            if process.poll() is None:
                stop_task_tree(process, root_start)
            shutil.rmtree(tmp, ignore_errors=True)  # workspace no longer under result_dir; don't fill /tmp

    results = result_dir / "task_results.jsonl"
    rows = []
    result_error = None
    if results.exists():
        try:
            rows = [json.loads(line) for line in results.read_text().splitlines() if line.strip()]
        except json.JSONDecodeError as error:
            result_error = f"Invalid result JSON: {error}"
        if not result_error and (
            len(rows) > 1 or (rows and (
                not isinstance(rows[0], dict) or rows[0].get("instance_id") != task_id
                or not isinstance(rows[0].get("resolved"), bool)
            ))
        ):
            result_error = f"Unexpected result rows for {task_id}"
        if result_error:
            rows = []
    if status == "completed" and process.returncode != 0:
        status = "process_error"
    if status == "completed" and result_error:
        status = "invalid_result"
    if status == "completed" and not rows:
        status = "missing_result"
    trace_path = result_dir / "traces" / f"trace_{task_id}.json"
    recall_audit = wiring_audit = None
    trace_error = None
    if trace_path.exists():
        try:
            trace = json.loads(trace_path.read_text())
            recall_audit = audit_trace(trace)
            wiring_audit = audit_wiring(trace)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError) as error:
            trace_error = f"Invalid trace: {error}"
    else:
        trace_error = "Trace not available"
    return {
        "id": task_id, "status": status, "rc": process.returncode,
        "seconds": round(time.monotonic() - start, 2), "graded": bool(rows),
        "result": rows[0] if rows else None,
        "result_error": result_error, "trace_error": trace_error,
        "recall_audit": recall_audit, "wiring_audit": wiring_audit,
        "result_dir": str(result_dir),
    }


def run_experiment(work, agent_dirs, task_file, task_ids, snapshots, base_urls, servers,
                   *, wiring_agent, wiring_tasks, jobs_by_gpu=None, rounds=4,
                   cohort="kaggle_memory_v9"):
    if sys.platform != "linux":
        raise RuntimeError("This runner requires Linux /proc")
    if len(task_ids) != len(set(task_ids)):
        raise ValueError("Duplicate task IDs")
    if any(not task or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in task)
           for task in task_ids):
        raise ValueError("Unsafe task ID")
    if jobs_by_gpu is not None:
        expected_jobs = {(rnd, arm, task) for rnd in range(1, rounds + 1)
                         for arm in agent_dirs for task in task_ids}
        jobs = [job for gpu in jobs_by_gpu for job in jobs_by_gpu[gpu]]
        if (set(jobs_by_gpu) != set(range(4)) or len(jobs) != len(expected_jobs)
                or set(jobs) != expected_jobs
                or any(len(lane) > CONCURRENCY for lane in jobs_by_gpu.values())):
            raise ValueError("Paired jobs must cover every task/round/arm once, with no queued wave")
    output = work / "memory_results"
    output.mkdir(exist_ok=False)
    progress = work / "memory_progress.json"
    records = []
    lock = threading.Lock()

    def persist(record):
        with lock:
            records.append(record)
            pending = progress.with_suffix(".tmp")
            pending.write_text(json.dumps({"cohort": cohort, "tasks": records}, indent=2))
            pending.replace(progress)
        print("TASK_END", {k: v for k, v in record.items()
                           if k not in {"result", "recall_audit", "wiring_audit"}}, flush=True)

    def one(gpu, round_number, arm, task, deadline, smoke=False):
        result_dir = output / arm / ("smoke" if smoke else f"round_{round_number}") / task
        command = [
            sys.executable, "-m", "swegemma", "eval",
            "--tasks", str(wiring_tasks if smoke else task_file),
            "--snapshots-dir", str(snapshots),
            "--results-dir", str(result_dir),
            "--submission-dir", str(wiring_agent if smoke else agent_dirs[arm]),
            "--sandbox", "subprocess", "--concurrency", "1",
            "--display", "quiet", "--task-id", task,
        ]
        for option, value in TASK_LIMITS.items():
            command += [f"--{option}", str(value)]
        print("TASK_SCHEDULED", gpu, round_number, arm, task, flush=True)
        record = run_task(command, result_dir, dict(os.environ, OPENAI_BASE_URL=base_urls[gpu],
                                                   OPENAI_API_KEY="EMPTY"),
                          task, SMOKE_SECONDS if smoke else TASK_SECONDS, deadline)
        record.update(gpu=gpu, round=round_number, arm=arm,
                      kind="synthetic_wiring" if smoke else "main")
        persist(record)
        return record

    def node(gpu, deadline):
        if jobs_by_gpu is not None:
            with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
                futures = [pool.submit(one, gpu, rnd, arm, task, deadline)
                           for rnd, arm, task in jobs_by_gpu[gpu]]
                for future in concurrent.futures.as_completed(futures):
                    future.result()
            return
        round_number = gpu + 1
        order = ["M_memory", "N_none"] if round_number % 2 else ["N_none", "M_memory"]
        for arm in order:
            with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
                futures = [pool.submit(one, gpu, round_number, arm, task, deadline) for task in task_ids]
                for future in concurrent.futures.as_completed(futures):
                    future.result()

    try:
        smoke = one(0, 0, "M_memory", WIRING_TASK_ID, time.monotonic() + SMOKE_SECONDS + 5, smoke=True)
        if (smoke["status"] != "completed" or not smoke["graded"]
                or not smoke["result"].get("resolved")
                or not smoke["recall_audit"] or not smoke["recall_audit"]["valid"]
                or not smoke["wiring_audit"] or not smoke["wiring_audit"]["valid"]):
            raise RuntimeError("Synthetic wiring smoke failed; task outputs preserved")
        print("WIRING_SMOKE_OK; synthetic fixture only, NOT a benchmark score", flush=True)
        deadline = time.monotonic() + EVALUATION_SECONDS
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(node, gpu, deadline) for gpu in range(4)]
            for future in concurrent.futures.as_completed(futures):
                future.result()
        measured = [record for record in records if record["kind"] == "main"]
        expected = rounds * len(task_ids)
        arms = {}
        for arm in agent_dirs:
            rows = [record for record in measured if record["arm"] == arm]
            graded = [record for record in rows if record["graded"]]
            arms[arm] = {
                "expected": expected, "graded": len(graded),
                "resolved_among_graded": sum(bool(record["result"].get("resolved")) for record in graded),
                "task_timeouts": sum(record["status"] == "task_timeout" for record in rows),
                "evaluation_deadline": sum(record["status"] == "evaluation_deadline" for record in rows),
                "not_started_deadline": sum(record["status"] == "not_started_deadline" for record in rows),
                "process_errors": sum(record["status"] in ("process_error", "missing_result", "invalid_result")
                                      for record in rows),
            }
        complete = all(value["graded"] == expected for value in arms.values())
        summary = {
            "complete": complete, "arms": arms,
            "paired_task_rounds": sum(
                all(any(r["round"] == rnd and r["arm"] == arm and r["id"] == task and r["graded"]
                        for r in measured) for arm in agent_dirs)
                for rnd in range(1, rounds + 1) for task in task_ids
            ),
            "warning": "Ungraded tasks are not scored failures; partial totals are not paired comparisons.",
        }
        if complete:
            wins = sum(
                sum(bool(r["result"].get("resolved")) for r in measured
                    if r["round"] == rnd and r["arm"] == "M_memory")
                > sum(bool(r["result"].get("resolved")) for r in measured
                      if r["round"] == rnd and r["arm"] == "N_none")
                for rnd in range(1, rounds + 1)
            )
            delivery = {
                arm: sum(bool(r["recall_audit"] and r["recall_audit"]["valid"])
                         for r in measured if r["arm"] == arm)
                for arm in agent_dirs
            }
            control_nonempty = sum(
                r["recall_audit"]["nonempty_recalls"] for r in measured
                if r["arm"] == "N_none" and r["recall_audit"]
            )
            summary.update(
                memory_round_wins=wins, delivery_by_arm=delivery,
                control_nonempty_recalls=control_nonempty,
                exploratory_score_signal=(wins >= min(3, rounds) and arms["M_memory"]["resolved_among_graded"]
                                          - arms["N_none"]["resolved_among_graded"] >= 4),
                treatment_delivered=(all(value >= min(99, expected) for value in delivery.values())
                                     and control_nonempty == 0),
            )
        (work / "memory_summary.json").write_text(json.dumps(summary, indent=2))
        print("EVALUATION_END", summary, flush=True)
    finally:
        for server in servers:
            server.stop()
