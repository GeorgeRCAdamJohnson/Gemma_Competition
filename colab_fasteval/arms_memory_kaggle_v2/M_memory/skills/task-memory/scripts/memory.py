"""Task-scoped candidate ledger. Standard library only; never edits source/index."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def git(workspace: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(workspace), *args], capture_output=True, timeout=30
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
    return text[:max(0, (budget - 30) // 6)] + "...[truncated]"


def recall(root: Path) -> dict:
    directory, state = load(root)
    _, current = snapshot(root, state["base"])
    attempts = []
    for attempt in state["attempts"][-3:]:
        number = attempt["id"]
        attempts.append({
            "id": number, "patch_sha256": attempt["patch_sha256"],
            "patch_bytes": attempt["patch_bytes"],
            "gate_observation": excerpt(attempt["gate_observation"], 200),
            "note_unverified": excerpt(attempt["note"], 120),
            "currently_applied": attempt["before"]["fingerprint"] == current["fingerprint"],
            "post_gate_recorded": attempt["after"] is not None,
            "patch_preview": excerpt(
                (directory / f"candidate_{number}.diff").read_text(encoding="utf-8", errors="replace"), 350
            ),
        })
    result = {
        "warning": "Gate feedback is an observation, NOT correctness ground truth. Read current source before editing.",
        "current_fingerprint": current["fingerprint"],
        "untracked_count": len(current["untracked"]),
        "note_unverified": excerpt(state["note"], 180),
        "candidate_count": len(state["attempts"]), "latest_candidates": attempts,
    }
    if len(json.dumps(result, ensure_ascii=True)) > 4000:
        raise ValueError("TASK_MEMORY_ERROR: recall exceeds 4000-character budget")
    state["recalls"] += 1
    save(directory, state)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", choices=("recall", "note", "show"), default="recall")
    parser.add_argument("--candidate", type=int)
    parser.add_argument("--note")
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    root = workspace()
    if args.action == "recall":
        print(json.dumps(recall(root), ensure_ascii=True))
    elif args.action == "note":
        if not args.note or len(args.note) > 2000:
            parser.error("--note must contain 1..2000 characters")
        directory, state = load(root)
        state["note"] = args.note
        save(directory, state)
        print("TASK_MEMORY: saved unverified agent note")
    else:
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
