"""Shared regression gate: protected tests, complete rollback, explicit failures."""
import ast
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import tomllib


memory = runpy.run_path(str(Path(__file__).with_name("memory.py")))
MAX_ATTEMPTS = 3


def changed(root, tree):
    return [os.fsdecode(name) for name in memory["git"](
        root, "diff", "--no-renames", "--name-only", "-z", tree
    ).split(b"\0") if name and not Path(os.fsdecode(name)).name.startswith(".adk_exec_")]


def forbidden_changes(root, state):
    paths = changed(root, state["protected_tree"])
    forbidden = [name for name in paths if memory["protected"](name)]
    if "pyproject.toml" in paths:
        before = memory["git"](root, "ls-tree", state["protected_tree"], "--", "pyproject.toml")
        original = (memory["git"](root, "show", state["protected_tree"] + ":pyproject.toml").decode()
                    if before else "")
        current = root / "pyproject.toml"
        try:
            def pytest_config(text):
                return tomllib.loads(text).get("tool", {}).get("pytest", {})
            if pytest_config(original) != pytest_config(
                current.read_text(encoding="utf-8") if current.exists() else ""
            ):
                forbidden.append("pyproject.toml")
        except tomllib.TOMLDecodeError:
            forbidden.append("pyproject.toml")
    return forbidden


def production_paths(root, base):
    return [name for name in changed(root, base) if not memory["protected"](name)]


def pick_tests(root, source):
    picked = []
    for name in source:
        path = Path(name)
        dotted = ".".join(path.with_suffix("").parts)
        parent = dotted.rpartition(".")[0]
        module = re.compile(
            r"\b(?:from|import)\s+" + re.escape(dotted) + r"\b"
            + (r"|\bfrom\s+" + re.escape(parent) + r"\s+import\s+" + re.escape(path.stem) + r"\b"
               if parent else "")
        )
        candidates = []
        for directory in ("tests", "test"):
            for test in sorted((root / directory).rglob("test_*.py")):
                score = 2 if test.stem == "test_" + path.stem.lstrip("_") else 0
                if module.search(test.read_text(encoding="utf-8", errors="replace")):
                    score += 1
                if score:
                    candidates.append((-score, test.relative_to(root).as_posix()))
        for _, test in sorted(candidates):
            if test not in picked:
                picked.append(test)
            if len(picked) == 2:
                return picked
    return picked


def pytest_result(root, files):
    command = [sys.executable, "-B", "-m", "pytest", "-q", "--no-header",
               "-p", "no:cacheprovider", "-o", "addopts=", "-rfE", "--maxfail=25", *files]
    try:
        directory, _ = memory["load"](root)
        with tempfile.TemporaryDirectory(dir=directory) as cache:
            process = subprocess.run(
                command, cwd=root, capture_output=True, text=True, timeout=90,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPYCACHEPREFIX=cache),
            )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("GATE_ERROR: selected tests exceeded 90 seconds") from error
    output = process.stdout + process.stderr
    if process.returncode not in (0, 1, 2):
        raise RuntimeError(f"GATE_ERROR: pytest exit {process.returncode}\n{output[-1200:]}")
    failures = set(re.findall(r"^(?:FAILED|ERROR) (\S+)", output, re.M))
    if process.returncode and not failures:
        raise RuntimeError("GATE_ERROR: unsuccessful pytest without parsed failures\n" + output[-1200:])
    return process.returncode, failures, output


def evaluate(root, state, files):
    if not files:
        return "REJECTED: no production change landed."
    for name in files:
        path = root / name
        if path.suffix == ".py" and path.exists():
            try:
                ast.parse(path.read_bytes(), filename=name)
            except SyntaxError as error:
                return f"REJECTED: syntax error in {name}: {error}"
    tests = pick_tests(root, [name for name in files if name.endswith(".py")])
    if not tests:
        return "ACCEPTED: syntax checked; NO relevant existing tests found. Issue correctness UNVERIFIED."
    rc, failures, output = pytest_result(root, tests)
    if rc == 0:
        return "ACCEPTED: regression tests pass (%s). This does NOT verify the issue contract." % ", ".join(tests)
    patch = memory["git"](root, "diff", "--binary", "--no-renames", state["base"], "--", *files)
    directory, _ = memory["load"](root)
    temporary = directory / "baseline_comparison.diff"
    temporary.write_bytes(patch)
    memory["restore_paths"](root, state["base"], files)
    try:
        _, baseline_failures, _ = pytest_result(root, tests)
    finally:
        memory["git"](root, "apply", str(temporary))
        temporary.unlink()
    new = sorted(failures - baseline_failures)
    if new:
        if rc == 2:
            return ("REJECTED: breaks import/collection: %s\n%s"
                    % (", ".join(new[:4]), output[-1800:]))
        return ("REJECTED: your edit makes %d existing test(s) fail: %s\n%s"
                % (len(new), ", ".join(new[:4]), output[-1800:]))
    return "ACCEPTED: no new regression failures. Issue correctness UNVERIFIED."


def _score(message):
    if message.startswith("ACCEPTED"):
        return 0
    if "syntax error" in message:
        return 900
    if "forbidden" in message:
        return 1000
    if "breaks import/collection" in message:
        return 500
    count = re.search(r"makes (\d+) existing test", message)
    return int(count.group(1)) if count else 500


def terminal_response(root, directory, state, gate):
    _, current = memory["snapshot"](root, state["base"])
    if current["fingerprint"] != gate["final_fingerprint"]:
        memory["git"](root, "add", "-N", ".")
        memory["restore_paths"](root, state["protected_tree"], forbidden_changes(root, state))
        memory["restore_paths"](root, state["base"], production_paths(root, state["base"]))
        patch = directory / f"gate_candidate_{gate['selected_candidate']}.diff"
        if patch.stat().st_size:
            memory["git"](root, "apply", str(patch))
        _, restored = memory["snapshot"](root, state["base"])
        if restored["fingerprint"] != gate["final_fingerprint"]:
            raise RuntimeError("GATE_ERROR: finalized candidate could not be restored exactly")
    print(gate["response"])


def _finalize(message, root=None, forbidden=None):
    root = root or memory["workspace"]()
    directory, state = memory["load"](root)
    path = directory / "gate_state.json"
    gate = json.loads(path.read_text()) if path.exists() else {"attempts": [], "terminal": False}
    if gate["terminal"]:
        terminal_response(root, directory, state, gate)
        return
    files = production_paths(root, state["base"])
    number = memory["record_candidate"](root, message)
    patch = directory / f"gate_candidate_{number}.diff"
    patch.write_bytes(memory["git"](
        root, "diff", "--binary", "--no-renames", state["base"], "--", *files
    ) if files else b"")
    memory["restore_paths"](root, state["protected_tree"], forbidden or [])
    gate["attempts"].append({"id": number, "score": _score(message), "bytes": patch.stat().st_size})
    if message.startswith("ACCEPTED"):
        gate["terminal"] = True
        gate["selected_candidate"] = number
        response = message + "\nCall submit_patch now."
    elif len(gate["attempts"]) < MAX_ATTEMPTS:
        memory["restore_paths"](root, state["base"], files)
        response = (message + "\nProduction edits were ROLLED BACK; tests/config were restored."
                    "\nThe failure describes the DISCARDED candidate, not the current baseline."
                    "\nReply RETRY (no tool calls).")
    else:
        memory["restore_paths"](root, state["base"], files)
        candidates = [attempt for attempt in gate["attempts"] if attempt["bytes"]] or gate["attempts"]
        best = min(candidates, key=lambda attempt: (attempt["score"], attempt["id"]))
        if best["bytes"]:
            memory["git"](root, "apply", str(directory / f"gate_candidate_{best['id']}.diff"))
        gate["terminal"] = True
        gate["selected_candidate"] = best["id"]
        response = (message + f"\nGlobal attempt limit reached. Restored best candidate #{best['id']}."
                    "\nCall submit_patch now.")
    memory["record_after"](root, number)
    if gate["terminal"]:
        _, final = memory["snapshot"](root, state["base"])
        gate["final_fingerprint"] = final["fingerprint"]
    gate["response"] = response
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(gate, indent=2))
    temporary.replace(path)
    print(response)


def main():
    root = memory["workspace"]()
    directory, state = memory["load"](root)
    if "protected_tree" not in state:
        raise RuntimeError("GATE_ERROR: missing pre-edit guard; fixer must recall before editing")
    path = directory / "gate_state.json"
    if path.exists():
        gate = json.loads(path.read_text())
        if gate["terminal"]:
            terminal_response(root, directory, state, gate)
            return
    memory["git"](root, "add", "-N", ".")
    forbidden = forbidden_changes(root, state)
    if forbidden:
        message = "REJECTED: forbidden test/runner changes: " + ", ".join(forbidden)
    else:
        message = evaluate(root, state, production_paths(root, state["base"]))
    _finalize(message, root, forbidden)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError) as error:
        print(f"REJECTED: GATE_ERROR {type(error).__name__}: {error}", file=sys.stderr)
        raise
