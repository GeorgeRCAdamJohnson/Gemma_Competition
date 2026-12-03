"""Mine the agent's real repo-wide search commands per task from the intel DB, for the filesystem-order probe.

Writes Outputs/fs-order-probe/probe_commands.json: {task: {"gold_files": [...], "commands": [[cmd, uses], ...]}}
Commands kept: read-only listing/search commands whose output depends on directory traversal order
(grep -r/-R, rg, git grep, find, ls -R, tree), the 8 most used per task across all recorded runs.
"""
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "Outputs" / "fs-order-probe"
ORDER_DEPENDENT = re.compile(r"(\bgrep\s+(-\S*\s+)*-\S*[rR]|\brg\b|\bgit\s+grep\b|\bfind\s|\bls\s+(-\S*\s+)*-\S*R|\btree\b)")
UNSAFE = re.compile(r"(>|\brm\b|\bmv\b|\bcp\b|\bsed\s+-i|\bpip\b|\bpython\b|\bpytest\b|\btee\b|&&|;|\$\(|`)")


def gold_files(patch):
    return sorted({l[6:].split("\t")[0] for l in patch.splitlines() if l.startswith("+++ b/")})


def main():
    tasks = {json.loads(l)["instance_id"]: json.loads(l) for l in open(ROOT / "tasks.jsonl", encoding="utf-8")}
    db = sqlite3.connect(ROOT / "kb" / "attempts.sqlite")
    uses = defaultdict(Counter)
    for task, cmd in db.execute("""
            select a.task, tc.command from tool_calls tc join traces t on t.trace_id = tc.trace_id
            join attempts_unique a on a.id = t.attempt_id
            where tc.tool = 'run_command' and tc.command is not null"""):
        c = " ".join(cmd.split())
        if task in tasks and ORDER_DEPENDENT.search(c) and not UNSAFE.search(c.replace("2>/dev/null", "")) \
                and len(c) < 300:
            uses[task][c] += 1
    out = {}
    for task, t in tasks.items():
        out[task] = {"repo": t["repo"], "gold_files": gold_files(t["patch"]),
                     "commands": uses[task].most_common(8)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "probe_commands.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    with_cmds = sum(1 for v in out.values() if v["commands"])
    print(f"tasks {len(out)}; with mined commands {with_cmds}; commands total "
          f"{sum(len(v['commands']) for v in out.values())}")
    for task in ("fastapi_14492", "fastapi_14077", "fastapi_14873", "fastapi_14463"):
        print(task, out[task]["gold_files"], out[task]["commands"][:3])


if __name__ == "__main__":
    main()
