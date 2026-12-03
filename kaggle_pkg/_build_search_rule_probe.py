"""CPU probe of the proposed search rule on the scorer-like /tmp order.

For every mined repo-wide `grep -r ...` command (no pipes), build the rule's form:
  file-list form:   grep -rl <same args> | sort     (file names only, sorted)
and run original and file-list form on a /tmp extraction. Gold-in-window is checked for both; for the file-list form
the 5,000-char window is the sorted name list. One session is enough: /tmp order is identical across machines
(filesystem-order probe). Builds Outputs/fs-order-probe/rule_pkg + probe_commands_rule.json.
"""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "Outputs" / "fs-order-probe"
GREP_R = re.compile(r"^grep\s+((?:-\S+\s+)*)")


def to_list_form(cmd):
    if "|" in cmd or not cmd.startswith("grep "):
        return None
    m = GREP_R.match(cmd)
    flags = m.group(1).split()
    if not any("r" in f.lstrip("-") or "R" in f for f in flags if f.startswith("-") and not f.startswith("--")):
        return None
    rest = cmd[m.end():]
    new_flags = [f for f in flags if f not in ("-n",)]
    return "grep -l " + " ".join(new_flags) + " " + rest + " | sort"


def main():
    src = json.loads((D / "probe_commands.json").read_text(encoding="utf-8"))
    out = {}
    pairs = 0
    for task, spec in src.items():
        cmds = []
        for cmd, uses in spec["commands"]:
            alt = to_list_form(cmd)
            if alt:
                cmds += [[cmd, uses], [alt, uses]]
                pairs += 1
        if cmds:
            out[task] = {"repo": spec["repo"], "gold_files": spec["gold_files"], "commands": cmds}
    (D / "probe_commands_rule.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    probe = (ROOT / "kaggle_pkg" / "fs_order_probe.py").read_text(encoding="utf-8")
    # /tmp only (scorer-like); keep work_a for reference
    probe = probe.replace('locations = {"work_a": WORK / "ws_a", "work_b": WORK / "ws_b", "tmp": Path("/tmp/ws_c")}',
                          'locations = {"tmp": Path("/tmp/ws_c")}')
    assert 'locations = {"tmp": Path("/tmp/ws_c")}' in probe
    code = ("import json, types\n"
            f"PROBE_SRC = {probe!r}\n"
            f"COMMANDS = json.loads({json.dumps(out)!r})\n"
            "mod = types.ModuleType('fs_order_probe')\n"
            "exec(compile(PROBE_SRC, 'fs_order_probe.py', 'exec'), mod.__dict__)\n"
            "mod.main(COMMANDS)\n")
    d = D / "rule_pkg"
    d.mkdir(parents=True, exist_ok=True)
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}},
          "cells": [{"cell_type": "code", "id": "probe", "metadata": {}, "execution_count": None, "outputs": [],
                     "source": code.splitlines(keepends=True)}]}
    (d / "search-rule-probe.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    meta = {"id": "comfyops/search-rule-probe", "title": "Search Rule Probe", "code_file": "search-rule-probe.ipynb",
            "language": "python", "kernel_type": "notebook", "is_private": True, "enable_gpu": False,
            "enable_tpu": False, "enable_internet": False, "dataset_sources": ["comfyops/gemma129-snapshots"],
            "kernel_sources": [], "competition_sources": [], "model_sources": []}
    (d / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"tasks {len(out)}; original/list-form pairs {pairs}; package {d}")
    for t in ("fastapi_14492", "rich_3718", "fastapi_15023"):
        if t in out:
            print(t, out[t]["commands"][:2])


if __name__ == "__main__":
    main()
