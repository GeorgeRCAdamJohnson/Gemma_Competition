"""Replay and freeze the original repair-decision development corpus."""

import argparse
import ast
from collections import Counter
from dataclasses import asdict
from difflib import unified_diff
from itertools import combinations
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import zipfile

from .packed_memory_lora import encode
from .repair_decision_cases import TRAIN, VALIDATION
from .tool_state_data import call, isolated_edit_engine, native_history, native_schemas, reply, sha, validate_native_rows


TAG = "e4b-repair-decisions-v1"
MAX_LENGTH = 4096
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "config.json")
WHEELS = ("adk_eval_core-0.1.0-py3-none-any.whl", "swegemma-0.2.11-py3-none-any.whl",
          "google_adk-1.36.1-py3-none-any.whl")
SYSTEM = "Make one focused edit_file call to repair the reported behavior without changing unrelated behavior."


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + "\n").encode()


def jsonl_bytes(rows):
    return "".join(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n" for row in rows).encode()


def zip_new(path, *entries):
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)


def snapshot(root, files):
    for name, source in files.items():
        (root / name).write_bytes(source.encode())


def behavior_test(files, source, check):
    tree = ast.parse(source)
    test_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]
    if not test_nodes or any(node.msg for node in test_nodes):
        raise ValueError(f"{check}: tests require unlabelled Python assertions")
    for node in test_nodes:
        node.msg = ast.Constant(f"{check}:{node.lineno}")
    script = ("import os, sys\nsys.path.insert(0, os.getcwd())\nfrom contract import *\n"
              + ast.unparse(tree) + "\n")
    with TemporaryDirectory(prefix="repair-replay-") as work:
        snapshot(Path(work), files)
        out = subprocess.run([sys.executable, "-I", "-B", "-"], cwd=work, input=script, timeout=10,
                             capture_output=True, encoding="utf-8")
    # Keep the actual assertion identity, but not a machine-specific traceback path.
    stderr = out.stderr.splitlines()
    failure = stderr[-1] if stderr else None
    acceptable = out.returncode == 0 and not stderr
    if out.returncode == 1 and failure and failure.startswith(f"AssertionError: {check}:"):
        acceptable = True
    if not acceptable or out.stdout:
        raise ValueError(f"Unexpected execution error: {check}: {out.returncode}: {out.stderr or out.stdout}")
    return {"exit_code": out.returncode, "last_stderr_line": failure}


def pinned_reader(wheel):
    # Run the pinned read implementation against a real local snapshot. Only the
    # Docker copy transport and the ADK budget context are not part of this fixture.
    with zipfile.ZipFile(wheel) as archive:
        code = ast.parse(archive.read("swegemma/tools/workspace.py"))
        helper = ast.parse(archive.read("swegemma/tools/base.py"))
    names = {"read_file", "_coerce_optional_int", "ok_response", "error_response", "_resolve_workspace_path"}
    nodes = [node for node in [*code.body, *helper.body]
             if isinstance(node, ast.FunctionDef) and node.name in names]
    if {node.name for node in nodes} != names or len(nodes) != len(names):
        raise ValueError("Unexpected pinned workspace read implementation")
    for node in nodes:
        node.decorator_list.clear()
    import tempfile
    from typing import Any
    scope = {"json": json, "Path": Path, "Any": Any, "tempfile": tempfile}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "pinned:workspace.py", "exec"), scope)
    resolve = scope["_resolve_workspace_path"]

    def observe(root, filename, ctx):
        resolve.__defaults__ = (root,)
        result = json.loads(scope["read_file"](ctx, filename))
        if result.get("status") != "ok" or result.get("is_truncated"):
            raise ValueError(f"Bad workspace observation: {result}")
        return result

    return observe


def replay(decision, split, observe, engine, tools):
    files = decision.files
    original = files[decision.target]
    if original.count(decision.old) != 1:
        raise ValueError("Edit anchor must uniquely identify one source span")
    args = {"filepath": decision.target, "old_string": decision.old, "new_string": decision.good}
    versions = {"baseline": files}
    changes = {}
    for label, replacement in (("passing", decision.good), ("negative", decision.wrong)):
        updated = engine.apply_replacement(original, decision.old, replacement)
        if updated.error_message or updated.new_content == original:
            raise ValueError(f"Native {label} edit failed: {updated.error_message}")
        versions[label] = {**files, decision.target: updated.new_content}
        changes[label] = "".join(unified_diff(original.splitlines(True), updated.new_content.splitlines(True),
                                             fromfile=decision.target, tofile=decision.target))
    if versions["passing"] == versions["negative"]:
        raise ValueError("Positive and negative edits are the same")

    outcomes = {}
    for label, version in versions.items():
        repeats = [{"issue": behavior_test(version, decision.issue_test, "issue_contract"),
                    "regressions": behavior_test(version, decision.regressions, "retained_behavior")}
                   for _ in range(2)]
        if repeats[0] != repeats[1]:
            raise ValueError(f"{label} behavioral result is not stable")
        exits = tuple(item["exit_code"] for item in repeats[0].values())
        if (label == "baseline" and exits != (1, 0)
                or label == "passing" and exits != (0, 0)
                or label == "negative" and exits == (0, 0)):
            raise ValueError(f"{label} unexpected issue/regression exit codes {exits}")
        outcomes[label] = {"workspace_sha256": sha(json_bytes(version)), "repeats": repeats}

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": decision.issue}]
    observation_hashes = {}
    with TemporaryDirectory(prefix="repair-observation-") as work:
        root = Path(work)
        snapshot(root, files)
        ctx = SimpleNamespace(docker=SimpleNamespace(copy_from=lambda _, p, dst: shutil.copyfile(p, dst)),
                              container_id="replay", harness=SimpleNamespace())
        for filename in sorted(files, key=lambda name: (name == decision.target, name)):
            read = observe(root, filename, ctx)
            observation_hashes[filename] = sha(json_bytes(read))
            messages.extend([call("read_file", {"filepath": filename}), reply("read_file", read)])
    row = {
        "id": decision.id, "family_id": decision.id, "split": split, "role": "fixer",
        "source_group": "original-development-authoring-v1",
        "workspace_sha256": outcomes["baseline"]["workspace_sha256"],
        "provenance": {"revision": TAG, "origin": "original authored Python fixture; no upstream code",
                       "license": "original project material; no third-party source incorporated",
                       "observation_sha256": observation_hashes},
        "slice_tags": [decision.category, "visible-symbol-same-anchor-negative"],
        "tools": tools, "messages": native_history([*messages, call("edit_file", args)]),
    }
    return row, {"fixture": asdict(decision), "outcomes": outcomes, "diffs": changes}


class Normalize(ast.NodeTransformer):
    def visit_Name(self, node):
        return ast.copy_location(ast.Name(id="_", ctx=node.ctx), node)

    def visit_arg(self, node):
        return ast.copy_location(ast.arg(arg="_"), node)

    def visit_Constant(self, node):
        return ast.copy_location(ast.Constant(value=type(node.value).__name__), node)

    def visit_FunctionDef(self, node):
        node.name = "_"
        return self.generic_visit(node)

    def visit_ClassDef(self, node):
        node.name = "_"
        return self.generic_visit(node)

    def visit_Attribute(self, node):
        node.attr = "_"
        return self.generic_visit(node)


def overlap_screen(cases):
    from difflib import SequenceMatcher

    profiles = {}
    for item in cases:
        source = "\n".join(item.files.values())
        revised = source.replace(item.old, item.good, 1)
        profiles[item.id] = (source, revised, " ".join(item.issue.casefold().split()),
                             ast.dump(Normalize().visit(ast.parse(source))),
                             ast.dump(Normalize().visit(ast.parse(revised))))
    collisions = []
    review_candidates = []
    for (a, left), (b, right) in combinations(profiles.items(), 2):
        if any(left[i] == right[i] for i in range(3)) or left[3:] == right[3:]:
            collisions.append([a, b])
        elif SequenceMatcher(None, left[2], right[2], autojunk=False).ratio() >= .80:
            review_candidates.append([a, b])
    return {"exact_or_joint_normalized_ast_collisions": collisions, "similar_issue_pairs": review_candidates,
            "benchmark_comparison": "not performed; benchmark sources, issues and patches not used in authoring"}


def build(wheelhouse, model, output):
    import transformers
    from transformers import AutoTokenizer

    if transformers.__version__ != "5.13.1":
        raise RuntimeError(f"Use pinned Transformers 5.13.1; found {transformers.__version__}")
    tokenizer_hashes = {name: sha((model / name).read_bytes()) for name in TOKENIZER_FILES}
    wheels = {name: sha((wheelhouse / name).read_bytes()) for name in WHEELS}
    native = native_schemas(wheelhouse)
    tools = [native[name] for name in ("read_file", "edit_file")]
    reader = pinned_reader(wheelhouse / WHEELS[1])
    engine = isolated_edit_engine(wheelhouse)
    tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True)
    rows, proofs, rejected, lengths = [], [], [], {}
    for split, cases in (("train", TRAIN), ("validation", VALIDATION)):
        for case in cases:
            try:
                row, proof = replay(case, split, reader, engine, tools)
                if row["id"] in lengths:
                    raise ValueError("Duplicate fixture ID")
                validate_native_rows([row])
                ids = encode(tokenizer, row, MAX_LENGTH)
                lengths[row["id"]] = [ids["prefix"], len(ids["input_ids"])]
            except (ValueError, SyntaxError, subprocess.TimeoutExpired) as exc:
                rejected.append({"id": case.id, "split": split, "reason": str(exc)})
                continue
            rows.append(row)
            proofs.append(proof)
    screen = overlap_screen([case for case in (*TRAIN, *VALIDATION) if case.id in lengths])
    output.mkdir(exist_ok=False, parents=True)
    zip_new(output / "replay-audit-v1.zip",
            ("replay.json", json_bytes(proofs)), ("rejections.json", json_bytes(rejected)),
            ("overlap.json", json_bytes(screen)), ("pinned_wheels.json", json_bytes(wheels)))
    if rejected or screen["exact_or_joint_normalized_ast_collisions"] or screen["similar_issue_pairs"]:
        raise ValueError(f"Corpus not frozen; inspect {output / 'replay-audit-v1.zip'}")
    counts = validate_native_rows(rows)
    attest = {
        "dataset_id": TAG, "family_counts": counts, "sealed_count": 0, "source_group_count": 1,
        "provenance": "One original authoring lineage; validation holds out cases, not source lineages.",
        "category_counts": {split: dict(Counter(row["slice_tags"][0] for row in rows if row["split"] == split))
                            for split in counts},
        "masked_prefix_total_tokens_by_id": lengths, "max_length": MAX_LENGTH,
        "max_observed_tokens": max(n for _, n in lengths.values()), "transformers_version": transformers.__version__,
        "tokenizer_files": tokenizer_hashes, "replay_verified_twice_per_version": len(proofs),
        "serving_parity": False, "training_ready": False,
        "surface": "Pinned read_file and edit_file schemas; real local source reads; not full G_startup.",
        "replay_audit_zip_sha256": sha((output / "replay-audit-v1.zip").read_bytes()),
    }
    zip_new(output / "repair-train-validation-v1.zip", ("attestation.json", json_bytes(attest)),
            *((f"{split}.jsonl", jsonl_bytes(row for row in rows if row["split"] == split))
              for split in counts))
    print(json.dumps({key: value for key, value in attest.items() if key != "masked_prefix_total_tokens_by_id"},
                     indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.wheelhouse, args.model, args.out)
