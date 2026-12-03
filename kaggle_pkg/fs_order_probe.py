"""Filesystem-order probe (CPU only, no model): does the agent's search output, cut at the harness's 5,000-char
limit, show the gold files the same way on every Kaggle machine?

For each of the 129 tasks: extract the task snapshot three times (two fresh dirs on /kaggle/working, one on /tmp),
run the task's most-used repo-wide search commands (mined from real traces), and record for every command:
sha1 of the full stdout (traversal order), length, whether each gold file appears within the first 5,000 chars,
and the char offset of the first gold mention. Also records the machine/filesystem identity.

Pre-registered predictions (GEMMA_EXPERIMENT_LOG.md, 2026-11-25 "filesystem-order probe"):
  P1 within a session and filesystem, repeated extraction gives identical output for (nearly) every command;
  P2 across sessions (separate kernels), order-dependent commands give different output for many tasks;
  P3 for some tasks the gold file is inside the 5,000-char window in some sessions and outside in others
     (fastapi_14492 `grep -r "MIT" .` expected among them).
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import tarfile
import time

LIMIT = 5000  # harness max_stdout_chars default (harness_src/x/swegemma/budget.py:30)
WORK = Path("/kaggle/working")


def find_snapshots(task_ids):
    for candidate in Path("/kaggle/input").rglob(task_ids[0] + ".tgz"):
        if all((candidate.parent / (t + ".tgz")).is_file() for t in task_ids):
            return candidate.parent
    archives = sorted(Path("/kaggle/input").rglob("snapshots.tar"))
    assert len(archives) == 1, ("Snapshots missing or ambiguous", archives)
    dest = Path("/tmp/probe_snapshots")
    dest.mkdir(exist_ok=True)
    with tarfile.open(archives[0]) as archive:
        archive.extractall(dest, filter="data")
    return dest


def extract(tgz, dest):
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with tarfile.open(tgz, "r:*") as tar:
        tar.extractall(dest, filter="data")
    entries = [p for p in dest.iterdir()]
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else dest


def run(cmd, cwd):
    try:
        p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=60,
                           errors="replace")
        return p.stdout, p.returncode
    except subprocess.TimeoutExpired:
        return "<TIMEOUT>", -9


def fs_info(path):
    out = subprocess.run(["df", "-T", str(path)], capture_output=True, text=True).stdout.strip().splitlines()
    return out[-1] if out else ""


def main(commands):
    t0 = time.time()
    task_ids = sorted(commands)
    snaps = find_snapshots(task_ids)
    ident = {"hostname": socket.gethostname(), "platform": platform.platform(),
             "working_fs": fs_info(WORK), "tmp_fs": fs_info("/tmp"),
             "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip()
             if Path("/proc/sys/kernel/random/boot_id").exists() else None}
    print("PROBE_IDENTITY", json.dumps(ident), flush=True)
    out = (WORK / "probe_results.jsonl").open("w", encoding="utf-8")
    locations = {"work_a": WORK / "ws_a", "work_b": WORK / "ws_b", "tmp": Path("/tmp/ws_c")}
    for i, task in enumerate(task_ids):
        spec = commands[task]
        tgz = snaps / f"{task}.tgz"
        if not tgz.is_file() or not spec["commands"]:
            continue
        for loc, base in locations.items():
            repo = extract(tgz, base)
            top = hashlib.sha1("\n".join(os.listdir(repo)).encode()).hexdigest()[:12]
            for cmd, uses in spec["commands"]:
                stdout, code = run(cmd, repo)
                window = stdout[:LIMIT]
                rec = {"task": task, "loc": loc, "cmd": cmd, "uses": uses, "exit": code,
                       "len": len(stdout), "sha1": hashlib.sha1(stdout.encode()).hexdigest()[:16],
                       "truncated": len(stdout) > LIMIT, "listdir_sha1": top,
                       "gold_in_window": {g: (g in window) for g in spec["gold_files"]},
                       "gold_in_full": {g: (g in stdout) for g in spec["gold_files"]},
                       "first_gold_offset": min([stdout.find(g) for g in spec["gold_files"] if g in stdout] or [-1]),
                       "head": window[:300]}
                out.write(json.dumps(rec) + "\n")
            shutil.rmtree(base, ignore_errors=True)
        if i % 10 == 0:
            print(f"PROBE_PROGRESS {i + 1}/{len(task_ids)} {time.time() - t0:.0f}s", flush=True)
            out.flush()
    out.close()
    (WORK / "probe_identity.json").write_text(json.dumps(ident, indent=1))
    print("PROBE_DONE", f"{time.time() - t0:.0f}s", flush=True)
