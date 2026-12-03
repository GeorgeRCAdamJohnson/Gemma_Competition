"""Task-scoped candidate ledger. Standard library only; never edits source/index."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


EVIDENCE_ENABLED = False


def git(workspace: Path, *args: str, env: dict | None = None) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(workspace), *args], capture_output=True, timeout=30, env=env
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace"))
    return result.stdout


def workspace() -> Path:
    candidates = [Path(p) for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    candidates.append(Path("/workspace"))
    home = os.environ.get("HOME")
    if home:
        candidates.append(Path(home).parent / "workspace")
    candidates.extend(p / "workspace" for p in (Path.cwd(), *Path.cwd().parents))
    candidates.append(Path.cwd())
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        result = subprocess.run(
            ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return Path(result.stdout.strip()).resolve()
    raise RuntimeError("TASK_MEMORY_ERROR: no task workspace found")


def identity(root: Path) -> tuple[Path, str]:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "_swegemma_baseline"],
        capture_output=True, timeout=10,
    )
    base = result.stdout.decode().strip() if result.returncode == 0 else git(root, "rev-parse", "HEAD").decode().strip()
    location = Path(git(root, "rev-parse", "--git-path", "task_memory").decode().strip())
    return (root / location).resolve(), base


def load(root: Path) -> tuple[Path, dict]:
    directory, base = identity(root)
    path = directory / "state.json"
    if not path.exists():
        return directory, {
            "version": 1, "workspace": str(root.resolve()), "base": base,
            "note": "", "recalls": 0, "attempts": [],
        }
    state = json.loads(path.read_text(encoding="utf-8"))
    if (state["version"] != 1 or state["workspace"] != str(root.resolve())
            or state["base"] != base):
        raise ValueError("TASK_MEMORY_ERROR: stale or foreign task state")
    if not isinstance(state["attempts"], list) or not isinstance(state["note"], str):
        raise ValueError("TASK_MEMORY_ERROR: malformed state")
    for number, attempt in enumerate(state["attempts"], 1):
        if attempt["id"] != number:
            raise ValueError("TASK_MEMORY_ERROR: invalid candidate sequence")
        patch = (directory / f"candidate_{number}.diff").read_bytes()
        if hashlib.sha256(patch).hexdigest() != attempt["patch_sha256"]:
            raise ValueError("TASK_MEMORY_ERROR: candidate checksum mismatch")
    return directory, state


def save(directory: Path, state: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / "state.tmp"
    temporary.write_text(json.dumps(state, ensure_ascii=True, indent=2), encoding="utf-8")
    temporary.replace(directory / "state.json")


def protected(name: str) -> bool:
    path = Path(name)
    return (
        any(part in {"test", "tests"} for part in path.parts)
        or path.name.startswith("test_") or path.name.endswith("_test.py")
        or path.name in {"conftest.py", "pytest.ini", "_swegemma_stubs.py",
                         "sitecustomize.py", "usercustomize.py"}
    )


def initialize_guard(root: Path) -> None:
    directory, state = load(root)
    if "protected_tree" in state:
        return
    directory.mkdir(parents=True, exist_ok=True)
    names = {
        os.fsdecode(name) for name in
        git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").split(b"\0")
        if name
    }
    # A private index preserves harness-injected tests/config without changing the real index.
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temporary) / "index"))
        git(root, "read-tree", state["base"], env=env)
        paths = sorted(name for name in names if protected(name) or name == "pyproject.toml")
        for offset in range(0, len(paths), 100):
            git(root, "add", "-A", "--", *paths[offset:offset + 100], env=env)
        state["protected_tree"] = git(root, "write-tree", env=env).decode().strip()
    save(directory, state)


def restore_paths(root: Path, tree: str, paths: list[str]) -> None:
    existing = {
        os.fsdecode(name) for name in git(root, "ls-tree", "-r", "--name-only", "-z", tree).split(b"\0")
        if name
    }
    retained = [name for name in paths if name in existing]
    for offset in range(0, len(retained), 100):
        git(root, "restore", "--source", tree, "--staged", "--worktree", "--",
            *retained[offset:offset + 100])
    for name in paths:
        if name not in existing:
            git(root, "rm", "--cached", "--ignore-unmatch", "--", name)
            (root / name).unlink(missing_ok=True)


def snapshot(root: Path, base: str) -> tuple[bytes, dict]:
    def included(name: str) -> bool:
        return (not Path(name).name.startswith(".adk_exec_")
                and name not in {"conftest.py", "pytest.ini", "_swegemma_stubs.py",
                                 "sitecustomize.py", "usercustomize.py"})

    changed = [
        os.fsdecode(name) for name in git(root, "diff", "--no-renames", "--name-only", "-z", base).split(b"\0")
        if name and included(os.fsdecode(name))
    ]
    patch = git(root, "diff", "--binary", "--no-ext-diff", "--no-renames", base, "--", *changed) if changed else b""
    untracked = {}
    for name in git(root, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0"):
        if name and included(os.fsdecode(name)):
            path = os.fsdecode(name)
            file = root / path
            data = os.fsencode(os.readlink(file)) if file.is_symlink() else file.read_bytes()
            untracked[path] = hashlib.sha256(data).hexdigest()
    digest = hashlib.sha256(patch + json.dumps(untracked, sort_keys=True).encode()).hexdigest()
    return patch, {"fingerprint": digest, "untracked": untracked}


def record_candidate(root: Path, verdict: str) -> int:
    directory, state = load(root)
    patch, current = snapshot(root, state["base"])
    number = len(state["attempts"]) + 1
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / f"candidate_{number}.diff").open("xb") as stream:
        stream.write(patch)
    state["attempts"].append({
        "id": number, "patch_sha256": hashlib.sha256(patch).hexdigest(),
        "before": current, "after": None, "gate_observation": verdict,
        "note": state["note"], "patch_bytes": len(patch),
    })
    save(directory, state)
    return number


def record_after(root: Path, number: int) -> None:
    directory, state = load(root)
    _, current = snapshot(root, state["base"])
    if state["attempts"][-1]["id"] != number:
        raise ValueError("TASK_MEMORY_ERROR: candidate changed during gate execution")
    state["attempts"][-1]["after"] = current
    save(directory, state)


def excerpt(text: str, budget: int) -> str:
    if len(json.dumps(text, ensure_ascii=True)) <= budget:
        return text
    marker = "...[truncated]"
    if len(json.dumps(marker)) > budget:
        raise ValueError("TASK_MEMORY_ERROR: excerpt budget cannot fit truncation marker")
    low, high = 0, min(len(text), budget)
    while low < high:
        middle = (low + high + 1) // 2
        if len(json.dumps(text[:middle] + marker, ensure_ascii=True)) <= budget:
            low = middle
        else:
            high = middle - 1
    return text[:low] + marker


def patch_preview(patch: str) -> str:
    changes = [line for line in patch.splitlines() if line.startswith(("+", "-", "@@"))]
    if changes:
        return excerpt("\n".join(changes) + "\n[context/metadata omitted]", 350)
    if patch:
        return excerpt("Non-text or metadata-only diff; use show.\n" + patch, 350)
    return ""


def gate_summary(observation: str) -> str:
    if len(json.dumps(observation, ensure_ascii=True)) <= 300:
        return observation
    lines = observation.splitlines()
    parts = [excerpt(lines[0], 110)]
    node = re.search(r"\S+\.py::\S+", observation)
    if node:
        parts.append("Test: " + node.group().rstrip(",;"))
    error = next((
        line.strip() for line in lines[1:]
        if line.lstrip().startswith("E ")
        or re.search(r"\b(?:\w+Error|Exception):", line)
    ), None)
    if error:
        parts.append(excerpt(error, 120))
    parts.append("[abridged]")
    return excerpt("\n".join(parts), 300)


def recall(root: Path) -> dict:
    initialize_guard(root)
    directory, state = load(root)
    _, current = snapshot(root, state["base"])
    attempts = []
    for attempt in state["attempts"][-3:] if EVIDENCE_ENABLED else []:
        number = attempt["id"]
        attempts.append({
            "id": number, "patch_sha256": attempt["patch_sha256"],
            "patch_bytes": attempt["patch_bytes"],
            "gate_observation": gate_summary(attempt["gate_observation"]),
            "note_unverified": excerpt(attempt["note"], 80),
            "currently_applied": attempt["before"]["fingerprint"] == current["fingerprint"],
            "failure_scope": (
                "candidate is applied; inspect current source"
                if attempt["before"]["fingerprint"] == current["fingerprint"]
                else "historical candidate, NOT current source; do not repair its old error in baseline"
            ),
            "post_gate_recorded": attempt["after"] is not None,
            "patch_preview": patch_preview(
                (directory / f"candidate_{number}.diff").read_text(encoding="utf-8", errors="replace")
            ),
        })
    result = {
        "warning": "Gate feedback is NOT task correctness. Historical errors may belong to rolled-back code.",
        "actions": 'run_skill_script args: {"action":"show","candidate":ID,"offset":0} or {"action":"note","note":"Contract: ... Change: ... Check: ..."}',
        "current_fingerprint": current["fingerprint"],
        "untracked_count": len(current["untracked"]),
        "note_unverified": excerpt(state["note"], 120) if EVIDENCE_ENABLED else "",
        "note_applies_to_current_source": (
            EVIDENCE_ENABLED and state.get("note_fingerprint") == current["fingerprint"]
        ),
        "candidate_count": len(state["attempts"]) if EVIDENCE_ENABLED else 0,
        "latest_candidates": attempts,
    }
    gate_path = directory / "gate_state.json"
    gate = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.exists() else {}
    result["gate_finalized"] = bool(gate.get("terminal"))
    result["attempts_remaining"] = max(0, 3 - len(gate.get("attempts", [])))
    if len(json.dumps(result, ensure_ascii=True)) > 4000:
        raise ValueError("TASK_MEMORY_ERROR: recall exceeds 4000-character budget")
    state["recalls"] += 1
    save(directory, state)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", choices=("recall", "note", "show"), default=None)
    parser.add_argument("--candidate", type=int)
    parser.add_argument("--note")
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    root = workspace()
    action = args.action
    if action is None:
        if args.note is not None:
            action = "note"
        elif args.candidate is not None:
            action = "show"
        else:
            action = "recall"
    if action == "recall":
        print(json.dumps(recall(root), ensure_ascii=True))
    elif action == "note":
        if not args.note or len(args.note) > 2000:
            parser.error("--note must contain 1..2000 characters")
        directory, state = load(root)
        state["note"] = args.note
        _, current = snapshot(root, state["base"])
        state["note_fingerprint"] = current["fingerprint"]
        save(directory, state)
        print("TASK_MEMORY: saved unverified agent note")
    else:
        if not EVIDENCE_ENABLED:
            parser.error("saved candidate evidence is withheld in this control")
        directory, state = load(root)
        if args.candidate is None or not 1 <= args.candidate <= len(state["attempts"]):
            parser.error("--candidate must identify an existing candidate")
        patch = (directory / f"candidate_{args.candidate}.diff").read_text(encoding="utf-8", errors="replace")
        if not 0 <= args.offset <= len(patch):
            parser.error("--offset must be within the saved patch")
        end = min(len(patch), args.offset + 3000)
        print(f"PATCH_CHARS {args.offset}:{end}/{len(patch)}; next --offset {end}")
        print(patch[args.offset:end])


if __name__ == "__main__":
    main()
