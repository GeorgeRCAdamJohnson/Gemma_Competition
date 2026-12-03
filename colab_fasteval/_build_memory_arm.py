"""Build identical-protocol evidence/withheld arms without overwriting prior runs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "arms_context_ab" / "N_none"
SKILL = HERE / "skill_task_memory"

PROTOCOL = """
## FIRST TOOL CALL: task-memory recall (also on EVERY retry)
Call the run_skill_script TOOL with this argument object:
{"skill_name": "task-memory", "file_path": "scripts/memory.py", "args": {"action": "recall"}}
This is a tool invocation, NOT a shell command. NEVER use run_command to run
memory.py. The script is packaged in the skill, NOT in the task repository;
python3 scripts/memory.py will fail. Do not search for or copy that script.
Do not call get_status, search, read, or edit before this recall.
This requirement applies on the first attempt AND after every verifier reply,
even when little budget remains. Then follow the normal edit workflow.
If gate_finalized is true, do NOT edit: reply DONE so the verifier submits.
Full patch: run_skill_script with skill_name="task-memory",
file_path="scripts/memory.py", args={"action":"show","candidate":1,"offset":0}.
Continue with the reported offset if needed. On retries, use show when a relevant
preview is truncated; previews are NOT apply-ready patches.
Save a short note using the same tool with
args={"action":"note","note":"Contract: ... Change: ... Check: <command/result or NOT RUN>"}.
These actions are available directly; do not rely on loading extra instructions.
Use saved evidence, gate observations and the actual workspace fingerprint.
A rejected patch is not necessarily semantically wrong.
If a test expectation conflicts with the exact requested contract, preserve that
distinction; do not broaden the edit or change tests to appease it. Never assume
a saved candidate is applied. Re-read the current source anchor before editing.
An error belonging to currently_applied=false is historical: do NOT fix that old
error in the clean baseline. Read current source before choosing an edit.
Regression tests passing is NOT evidence that the issue is resolved.
Never invent an API: verify an unfamiliar attribute/argument in local source.
Keep command output bounded (targeted spans, grep -m, or head -80), not entire
large modules or test logs. Keep reasoning short and bank an edit early.
"""

VERIFIER = """You are the VERIFIER. The fixer has edited and checked the requested contract.
1. Invoke the run_skill_script TOOL with
   {"skill_name":"submit-gate","file_path":"scripts/check.py"}.
2. If its result contains "Call submit_patch now", invoke the actual submit_patch
   TOOL once, then stop. Printing "submit_patch" is NOT a tool call.
   This path requires TWO tool calls: gate followed by submit_patch.
3. If its result contains "Reply RETRY", make no more calls and reply
   RETRY: <short failure>. This describes a discarded candidate, not current code.
Never submit on GATE_ERROR or a failed/missing gate response. Report the error.
"""


def hashes(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one occurrence of {old!r}")
    return text.replace(old, new, 1)


def build(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    baseline = hashes(SOURCE)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="memory-build-", dir=output.parent) as temporary:
        staged = Path(temporary) / "arms"
        for name in ("N_none", "M_memory"):
            shutil.copytree(SOURCE, staged / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("N_none", "M_memory"):
            _configure(staged / name, evidence=name == "M_memory")
        if hashes(SOURCE) != baseline:
            raise RuntimeError("Frozen source changed during build")
        manifest = {"mechanism": "task-state-memory-evidence-ablation", "protocol_revision": 6,
                    "recall_representation": "change-first-v2", "source_files": baseline,
                    "baseline_files": hashes(staged / "N_none"),
                    "memory_files": hashes(staged / "M_memory"), "skill_files": hashes(SKILL)}
        (staged / "build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        staged.rename(output)
    return manifest


def _configure(arm: Path, evidence: bool) -> None:
    shutil.copytree(SKILL, arm / "skills" / "task-memory",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "check.py"))
    for script in ("memory.py", "check.py"):
        shutil.copy2(SKILL / "scripts" / script, arm / "skills" / "submit-gate" / "scripts" / script)
    if not evidence:
        for skill in ("task-memory", "submit-gate"):
            script = arm / "skills" / skill / "scripts" / "memory.py"
            script.write_text(replace_once(script.read_text(encoding="utf-8"),
                                           "EVIDENCE_ENABLED = True",
                                           "EVIDENCE_ENABLED = False"), encoding="utf-8")
    fixer = arm / "sub_agents" / "fixer.yaml"
    fixer.write_text(replace_once(
        fixer.read_text(encoding="utf-8"), "tools:\n",
        "skills:\n  - skills/task-memory\ntools:\n",
    ), encoding="utf-8")
    prompt = arm / "sub_agents" / "prompts" / "fixer.md"
    instructions = replace_once(
        prompt.read_text(encoding="utf-8"),
        "## THE BUDGET ORACLE \u2014 READ THIS FIRST (this is the single most important rule)",
        "## THE BUDGET ORACLE (after the required task-memory recall)",
    )
    instructions = replace_once(
        instructions,
        "5. RETRY RULE: if the latest message is `RETRY: ...`, a previous attempt was rejected and UNDONE - the source files are back to their ORIGINAL text. Start fresh from the task below: locate, re-read the exact span, and make a DIFFERENT fix than the one that failed (the RETRY line names what broke). Then reply `DONE:` as usual.",
        "5. RETRY RULE: FIRST call the run_skill_script tool for task-memory recall, "
        "exactly as above. Do not start with get_status or a shell command. "
        "The gate rolls back production edits and restores protected tests/config. "
        "Use the recalled observations and actual applied-state fingerprint; "
        "re-read the current source anchor before the next edit. Choose the next "
        "fix against the task's exact contract, not a blind repeat or a blind "
        "assumption that a rejected candidate is semantically wrong. Then reply "
        "`DONE:` as usual.",
    )
    instructions = replace_once(
        instructions,
        'The moment `edit_file` returns status "ok", you are finished: reply `DONE:` (see step 3).',
        'After the edit, save the task-memory note in step 3, then reply `DONE:`.')
    instructions = replace_once(
        instructions,
        '3. You do NOT submit and you do NOT have `submit_patch`. The moment your edit has applied (`edit_file` returned status "ok"), reply with ONE line starting `DONE:` that names the file you changed, and make NO more tool calls.',
        '3. You do NOT submit. After editing, save a brief task-memory note (Contract, '
        'Change, and the exact source lines you changed) with the run_skill_script tool, '
        'then reply `DONE:` with the changed file. Do NOT run tests yourself; the '
        'verifier runs the regression gate.')
    instructions = replace_once(instructions, "conftest.py, pytest.ini, pyproject.toml",
                                "conftest.py, pytest.ini, or pytest settings inside pyproject.toml")
    instructions = replace_once(
        instructions, "Do not try to test or submit yourself.",
        "Do not submit yourself; the verifier runs the regression gate.",
    )
    instructions += ("\nProduction metadata such as dependency declarations in pyproject.toml "
                     "may be edited when the task requires it. Never alter pytest settings.\n")
    prompt.write_text(PROTOCOL.lstrip() + "\n" + instructions, encoding="utf-8")
    sampling = arm / "sub_agents" / "configs" / "sampling.yaml"
    sampling.write_text(replace_once(sampling.read_text(encoding="utf-8"),
                                     "include_thoughts: true", "include_thoughts: false"),
                        encoding="utf-8")
    (arm / "sub_agents" / "prompts" / "verifier.md").write_text(VERIFIER, encoding="utf-8")
    (arm / "skills" / "submit-gate" / "SKILL.md").write_text(
        "---\nname: submit-gate\ndescription: Checks syntax and regression tests, protects "
        "test files and enforces a global three-candidate limit.\n---\n"
        "Call scripts/check.py. Never submit on a script error. Regression acceptance "
        "does not establish the requested issue is solved.\n", encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "arms_memory_kaggle_v8")
    print(json.dumps(build(parser.parse_args().out.resolve()), indent=2))
