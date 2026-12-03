"""Replay the first original, non-security evidence-to-edit fixtures on CPU."""

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if __package__:
    from .tool_state_data import isolated_edit_engine
else:
    from tool_state_data import isolated_edit_engine


@dataclass(frozen=True)
class Fixture:
    family: str
    before: str
    anchor: str
    passing: str
    negative: str
    issue: str
    issue_test: str
    regressions: str


FIXTURES = (
    Fixture(
        "display-override",
        "def unit_label(value, unit, override=None):\n    return f'{value} {override or unit}'\n",
        "    return f'{value} {override or unit}'",
        "    suffix = unit if override is None else override\n    return f'{value} {suffix}'.rstrip()",
        "    suffix = unit if not override else override\n    return f'{value} {suffix}'.rstrip()",
        "An explicit empty override suppresses the unit. Omission should still use the default unit.",
        "assert unit_label(4, 'cm', '') == '4', 'issue_contract'",
        "assert unit_label(4, 'cm') == '4 cm'\nassert unit_label(4, 'cm', 'px') == '4 px'",
    ),
    Fixture(
        "copy-nested-totals",
        "def add_item(records, key, delta):\n    result = records.copy()\n"
        "    result[key]['total'] += delta\n    return result\n",
        "    result[key]['total'] += delta",
        "    result[key] = {**result[key], 'total': result[key]['total'] + delta}",
        "    result[key] = {'total': result[key]['total'] + delta}",
        "Adding to one total must not mutate the input or drop the record's other fields.",
        "original = {'a': {'total': 4, 'label': 'apples'}}\n"
        "out = add_item(original, 'a', 2)\n"
        "assert (original, out) == ({'a': {'total': 4, 'label': 'apples'}},\n"
        "                            {'a': {'total': 6, 'label': 'apples'}}), 'issue_contract'",
        "assert add_item({'a': {'total': 2}}, 'a', -1) == {'a': {'total': 1}}",
    ),
    Fixture(
        "half-open-bins",
        "def in_bin(points, lower, upper):\n    return [point for point in points if lower <= point <= upper]\n",
        "lower <= point <= upper",
        "lower <= point < upper",
        "lower < point < upper",
        "Adjacent bins must include the lower bound and exclude the upper bound.",
        "assert in_bin([0, 1, 2, 3], 1, 3) == [1, 2], 'issue_contract'",
        "assert in_bin([4, 2, -2, 2], 0, 4.5) == [4, 2, 2]\nassert in_bin([], 0, 5) == []",
    ),
    Fixture(
        "first-label",
        "def by_label(entries):\n    return {entry[0]: entry[1] for entry in entries}\n",
        "    return {entry[0]: entry[1] for entry in entries}",
        "    labels = {}\n    for key, value in entries:\n        labels.setdefault(key, value)\n    return labels",
        "    labels = {}\n    for key, value in entries:\n        if not labels.get(key):\n            labels[key] = value\n    return labels",
        "Keep the first value for each label, even when that value is zero.",
        "assert by_label([('x', 0), ('x', 3)]) == {'x': 0}, 'issue_contract'",
        "assert by_label([('x', 2), ('y', 3)]) == {'x': 2, 'y': 3}\nassert by_label([]) == {}",
    ),
    Fixture(
        "direct-child-labels",
        "def direct_children(paths, parent):\n    prefix = parent + '/'\n"
        "    return [path for path in paths if path.startswith(prefix)]\n",
        "    return [path for path in paths if path.startswith(prefix)]",
        "    return [path for path in paths if path.startswith(prefix) and '/' not in path[len(prefix):]]",
        "    return [path for path in paths if path.startswith(prefix) and path.count('/') == 1]",
        "For a nested parent, return its direct children but not deeper descendants or sibling branches.",
        "assert direct_children(['a/b/c', 'a/b/c/d', 'a/z'], 'a/b') == ['a/b/c'], 'issue_contract'",
        "assert direct_children(['p/one', 'q/one'], 'p') == ['p/one']\nassert direct_children([], 'p') == []",
    ),
)


def check(source, assertion, *, expected_failure, family, check_name):
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-"], input=f"{source}\n{assertion}\n",
        capture_output=True, encoding="utf-8", timeout=10,
    )
    lines = result.stderr.splitlines()
    expected_error = (
        result.returncode == 1 and bool(lines) and lines[-1] == "AssertionError: issue_contract"
    )
    if (expected_failure and not expected_error) or (not expected_failure and result.returncode):
        raise ValueError(f"{family}/{check_name}: unexpected exit {result.returncode}\n{result.stderr}")
    return {"exit_code": result.returncode, "assertion": "issue_contract" if expected_error else None}


def replay(wheels):
    engine = isolated_edit_engine(wheels)
    receipts = []
    for fixture in FIXTURES:
        versions = {"baseline": fixture.before}
        if fixture.before.count(fixture.anchor) != 1:
            raise ValueError(f"{fixture.family}: anchor must identify one current span")
        for label, replacement in (("passing", fixture.passing), ("negative", fixture.negative)):
            result = engine.apply_replacement(fixture.before, fixture.anchor, replacement)
            if result.error_message or result.new_content == fixture.before:
                raise ValueError(f"{fixture.family}/{label}: edit failed: {result.error_message}")
            versions[label] = result.new_content
        checks = {}
        for label, source in versions.items():
            checks[label] = {
                "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                "issue": check(source, fixture.issue_test, expected_failure=label != "passing",
                               family=fixture.family, check_name=f"{label}/issue"),
                "regressions": check(source, fixture.regressions, expected_failure=False,
                                     family=fixture.family, check_name=f"{label}/regressions"),
            }
        receipts.append({"family": fixture.family, "issue": fixture.issue, "checks": checks})
    wheel = wheels / "adk_eval_core-0.1.0-py3-none-any.whl"
    return {"status": "seed_replays_passed", "training_ready": False,
            "edit_core_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(), "families": receipts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(replay(args.wheels), indent=2))
