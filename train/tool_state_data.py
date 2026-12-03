"""Original CPU tool-state fixtures; no benchmark repairs and no GPU allocation."""
import argparse
import ast
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import types
import zipfile


ROOT = Path(__file__).resolve().parents[1]
MEMORY = ROOT / "colab_fasteval" / "arms_memory_kaggle_v8" / "M_memory" / "skills" / "task-memory" / "scripts" / "memory.py"
FIXER_TOOLS = ("run_command", "read_file", "edit_file", "write_file", "get_status",
               "get_code_neighbors", "search_similar_code", "get_code_subgraph")
SKILL_CLASSES = ("ListSkillsTool", "LoadSkillTool", "LoadSkillResourceTool", "RunSkillScriptTool")
BEHAVIORS = ("fresh_recall", "already_applied", "anchor_missing", "truncated_candidate",
             "historical_error", "unknown_api", "done_handoff", "verifier_outcome")
FAMILIES = [
    ("increment", "def advance(value):\n    return value - 1\n", "value - 1", "value + 1", "assert advance(4) == 5"),
    ("boundary", "def full(size, capacity):\n    return size > capacity\n", "size > capacity", "size >= capacity", "assert full(3, 3)"),
    ("separator", "def labels(values):\n    return ''.join(values)\n", "''.join(values)", "','.join(values)", "assert labels(['a', 'b']) == 'a,b'"),
    ("fallback", "def choose(value, default):\n    return value or default\n", "value or default", "default if value is None else value", "assert choose(0, 9) == 0"),
    ("mutation", "def extend(values, item):\n    result = values\n    result.append(item)\n    return result\n", "result = values", "result = list(values)", "x = [1]\nextend(x, 2)\nassert x == [1]"),
    ("casefold", "def matches(left, right):\n    if left == right:\n        return True\n    return False\n", "if left == right:", "if left.casefold() == right.casefold():", "assert matches('Blue', 'BLUE')"),
    ("ordering", "def earliest(values):\n    ordered = sorted(values, reverse=True)\n    return ordered[0]\n", "reverse=True", "reverse=False", "assert earliest([7, 2, 4]) == 2"),
    ("negative", "def bounded(value):\n    if value < 0:\n        return value\n    return min(value, 10)\n", "return value\n", "return 0\n", "assert bounded(-3) == 0"),
    ("iterator", "def last(values):\n    result = None\n    for value in values:\n        result = value\n        break\n    return result\n", "        break\n", "        continue\n", "assert last(iter([1, 2, 3])) == 3"),
    ("suffix", "def strip_end(value):\n    return value.replace('.tmp', '')\n", "value.replace('.tmp', '')", "value.removesuffix('.tmp')", "assert strip_end('x.tmp.data.tmp') == 'x.tmp.data'"),
    ("mapping", "def invert(mapping):\n    return {key: value for key, value in mapping.items()}\n", "{key: value for key, value in mapping.items()}", "{value: key for key, value in mapping.items()}", "assert invert({'left': 'right'}) == {'right': 'left'}"),
    ("finally", "def record(events):\n    try:\n        events.append('start')\n        return True\n    finally:\n        events.append('start')\n", "finally:\n        events.append('start')", "finally:\n        events.append('end')", "events = []\nrecord(events)\nassert events == ['start', 'end']"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def annotation_schema(node):
    if isinstance(node, ast.Name) and node.id in ("str", "int", "bool"):
        return {"type": {"str": "string", "int": "integer", "bool": "boolean"}[node.id]}
    if isinstance(node, ast.Constant) and node.value is None:
        return {"type": "null"}
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return {"anyOf": [annotation_schema(node.left), annotation_schema(node.right)]}
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "list":
        return {"type": "array", "items": annotation_schema(node.slice)}
    raise ValueError(f"Unsupported pinned tool annotation: {ast.dump(node)}")


def native_schemas(wheels):
    """Reconstruct legacy static schemas, not ADK serving declarations."""
    functions = {}
    with zipfile.ZipFile(wheels / "swegemma-0.2.11-py3-none-any.whl") as archive:
        for path in ("workspace", "execution", "graph"):
            tree = ast.parse(archive.read(f"swegemma/tools/{path}.py").decode())
            for factory in tree.body:
                if not isinstance(factory, ast.FunctionDef) or not factory.name.startswith("make_"):
                    continue
                function = next(node for node in factory.body if isinstance(node, ast.FunctionDef))
                properties, required = {}, []
                defaults = [None] * (len(function.args.args) - len(function.args.defaults)) + function.args.defaults
                for arg, default in zip(function.args.args, defaults):
                    if arg.annotation is None:
                        raise ValueError(f"Unannotated native argument: {arg.arg}")
                    properties[arg.arg] = annotation_schema(arg.annotation)
                    if default is None:
                        required.append(arg.arg)
                functions[factory.name.removeprefix("make_")] = {
                    "description": (ast.get_docstring(function) or "").split("\n\n")[0],
                    "parameters": {"type": "object", "properties": properties, "required": required},
                }
    with zipfile.ZipFile(wheels / "google_adk-1.36.1-py3-none-any.whl") as archive:
        tree = ast.parse(archive.read("google/adk/tools/skill_toolset.py").decode())
        for cls in tree.body:
            if not isinstance(cls, ast.ClassDef) or cls.name not in SKILL_CLASSES:
                continue
            init = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
            constructor = next(node for node in ast.walk(init) if isinstance(node, ast.Call)
                               and isinstance(node.func, ast.Attribute) and node.func.attr == "__init__")
            keywords = {kw.arg: ast.literal_eval(kw.value) for kw in constructor.keywords
                        if kw.arg in ("name", "description")}
            declaration = next(node for node in cls.body
                               if isinstance(node, ast.FunctionDef) and node.name == "_get_declaration")
            schema = next(kw.value for node in ast.walk(declaration) if isinstance(node, ast.Call)
                          for kw in node.keywords if kw.arg == "parameters_json_schema")
            functions[keywords["name"]] = {
                "description": keywords["description"], "parameters": ast.literal_eval(schema),
            }
    return {name: {"type": "function", "function": {"name": name, **body}}
            for name, body in functions.items()}


def isolated_edit_engine(wheels):
    with zipfile.ZipFile(wheels / "adk_eval_core-0.1.0-py3-none-any.whl") as archive:
        errors_source = archive.read("adk_eval_core/errors.py").decode()
        edit_source = archive.read("adk_eval_core/editing/edit.py").decode()
    errors = types.ModuleType("_fixture_native_errors")
    exec(compile(errors_source, "pinned:adk_eval_core/errors.py", "exec"), errors.__dict__)
    tree = ast.parse(edit_source)
    imports = [node for node in tree.body if isinstance(node, ast.ImportFrom)
               and node.module == "adk_eval_core.errors"]
    if len(imports) != 1 or [name.name for name in imports[0].names] != ["AmbiguousMatchError"]:
        raise ValueError("Pinned edit engine imports changed")
    tree.body.remove(imports[0])
    module = types.ModuleType("_fixture_native_edit")
    module.__dict__["AmbiguousMatchError"] = errors.__dict__["AmbiguousMatchError"]
    sys.modules[module.__name__] = module
    # Isolate only the package's eager ADK-plugin import, not the editing algorithm.
    exec(compile(tree, "pinned:adk_eval_core/editing/edit.py", "exec"), module.__dict__)
    return module


def call(name, arguments):
    return {"role": "assistant", "tool_calls": [{
        "id": "fixture_call", "type": "function",
        "function": {"name": name, "arguments": arguments},
    }]}


def reply(name, value):
    return {"role": "tool", "tool_call_id": "fixture_call", "name": name,
            "content": json.dumps(value, ensure_ascii=True)}


def skill(action, **arguments):
    return call("run_skill_script", {"skill_name": "task-memory", "file_path": "scripts/memory.py",
                                     "args": {"action": action, **arguments}})


def native_history(messages):
    result = copy.deepcopy(messages)
    pending = []
    number = 0
    for message in result:
        for item in message.get("tool_calls", []):
            old_id = item["id"]
            item["id"] = f"fixture_{number}"
            number += 1
            pending.append((old_id, item["function"]["name"], item["id"]))
        if message["role"] == "tool":
            old_id, name, new_id = pending.pop(0)
            if message["tool_call_id"] != old_id or message["name"] != name:
                raise ValueError("Mismatched fixture response during native serialization")
            message["tool_call_id"] = new_id
    return result


def validate_rows(rows):
    counts = validate_native_rows(rows)
    if not all(counts.get(split) for split in ("train", "validation", "test")):
        raise ValueError("Each family-disjoint split must be nonempty")
    return counts


def validate_native_rows(rows):
    from jsonschema import Draft202012Validator

    ids, families = set(), {}
    counts = Counter()
    for row in rows:
        if not isinstance(row.get("id"), str) or row["id"] in ids:
            raise ValueError("Missing or duplicate example ID")
        ids.add(row["id"])
        if row.get("split") not in ("train", "validation", "test"):
            raise ValueError("Invalid data split")
        if row.get("role") not in ("fixer", "verifier"):
            raise ValueError("Invalid agent role")
        family = row.get("family_id")
        if not isinstance(family, str) or not family:
            raise ValueError("Missing scenario family")
        if family in families and families[family] != row["split"]:
            raise ValueError("Scenario family leaks across splits")
        families[family] = row["split"]
        counts[row["split"]] += 1
        tools = {}
        for tool in row["tools"]:
            function = tool["function"]
            if function["name"] in tools:
                raise ValueError("Duplicate tool schema")
            Draft202012Validator.check_schema(function["parameters"])
            tools[function["name"]] = function["parameters"]
        messages = row["messages"]
        if not messages or messages[-1].get("role") != "assistant":
            raise ValueError("Training target must be an assistant turn")
        pending = []
        call_ids = set()
        for message in messages:
            if pending:
                if (message["role"] != "tool" or message.get("tool_call_id") != pending[0][0]
                        or message.get("name") != pending[0][1]):
                    raise ValueError("Missing or mismatched native tool response")
                pending.pop(0)
                continue
            if message["role"] == "tool":
                raise ValueError("Orphan tool response")
            calls = message.get("tool_calls", [])
            if calls and (message["role"] != "assistant" or message.get("content")):
                raise ValueError("Mixed or non-assistant tool target")
            for item in calls:
                if not isinstance(item.get("id"), str) or not item["id"] or item["id"] in call_ids:
                    raise ValueError("Missing or duplicate native call ID")
                call_ids.add(item["id"])
                function = item["function"]
                name = function["name"]
                if name not in tools or not isinstance(function["arguments"], dict):
                    raise ValueError("Undeclared tool or non-object native arguments")
                Draft202012Validator(tools[name]).validate(function["arguments"])
                if set(function["arguments"]) - set(tools[name].get("properties", {})):
                    raise ValueError("Unknown native tool argument")
                if message is not messages[-1]:
                    pending.append((item["id"], name))
            if message is messages[-1] and not calls and not message.get("content"):
                raise ValueError("Empty assistant target")
        if row["role"] == "fixer" and any(
                item["function"]["name"] == "submit_patch" for item in messages[-1].get("tool_calls", [])):
            raise ValueError("Fixer cannot submit")
    return dict(counts)


def audit_tokenizer(dataset, tokenizer_directory, *, legacy_metadata_override=False, max_length=2048,
                    receipt_path=None):
    import transformers
    from transformers import AutoTokenizer
    if __package__:
        from .packed_memory_lora import encode
    else:
        from packed_memory_lora import encode

    raw = dataset.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    validate_rows(rows)
    options = {"extra_special_tokens": {}} if legacy_metadata_override else {}
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_directory, local_files_only=True, **options)
    lengths, rejected = [], []
    for row in rows:
        try:
            encoded = encode(tokenizer, row, max_length)
        except ValueError as error:
            rejected.append({"id": row["id"], "error": str(error)})
        else:
            lengths.append({"id": row["id"], "tokens": len(encoded["input_ids"]),
                            "supervised_tokens": len(encoded["input_ids"]) - encoded["prefix"]})
    report = {
        "dataset_sha256": sha(raw), "max_length": max_length,
        "accepted": len(lengths), "rejected": rejected, "lengths": lengths,
        "legacy_metadata_override": legacy_metadata_override,
        "transformers_version": transformers.__version__, "return_dict": False,
        "serving_template_equivalence_verified": False,
        "tokenizer_sha256": sha((tokenizer_directory / "tokenizer.json").read_bytes()),
        "tokenizer_config_sha256": sha((tokenizer_directory / "tokenizer_config.json").read_bytes()),
        "template_sha256": sha(json.dumps(tokenizer.chat_template, sort_keys=True).encode()),
        "training_ready": False,
    }
    report_path = receipt_path if receipt_path is not None else dataset.parent / "tokenization_receipt.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def generate(wheels, output, *, cases=None):
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    schemas = native_schemas(wheels)
    engine = isolated_edit_engine(wheels)
    memory = runpy.run_path(str(MEMORY))
    wheel_hashes = {path.name: sha(path.read_bytes()) for path in (
        wheels / "swegemma-0.2.11-py3-none-any.whl",
        wheels / "google_adk-1.36.1-py3-none-any.whl",
        wheels / "adk_submission-0.2.13-py3-none-any.whl",
        wheels / "adk_eval_core-0.1.0-py3-none-any.whl",
    )}
    schema_hash = sha(json.dumps(schemas, sort_keys=True, separators=(",", ":")).encode())
    rows = []
    receipts = []
    if cases is None:
        cases = [
            {"case_id": family, "family_id": family,
             "split": "train" if index < 8 else "validation" if index < 10 else "test",
             "before": before, "old": old, "new": new, "oracle": oracle}
            for index, (family, before, old, new, oracle) in enumerate(FAMILIES)
        ]
    case_ids = set()
    family_splits = {}
    case_digest = hashlib.sha256()
    for index, case in enumerate(cases):
        case_digest.update(json.dumps(case, sort_keys=True, separators=(",", ":")).encode() + b"\n")
        family, case_id, split = case["family_id"], case["case_id"], case["split"]
        if case_id in case_ids or split not in ("train", "validation", "test"):
            raise ValueError(f"Duplicate case or invalid split: {case_id}")
        if family in family_splits and family_splits[family] != split:
            raise ValueError(f"Source family crosses splits: {family}")
        family_splits[family] = split
        case_ids.add(case_id)
        before, old, new, oracle = (case[key] for key in ("before", "old", "new", "oracle"))
        result = engine.apply_replacement(before, old, new)
        if result.error_message:
            raise ValueError(result.error_message)
        after = result.new_content
        baseline_failed = False
        try:
            exec(compile(before + "\n" + oracle, f"{family}.py", "exec"), {})
        except AssertionError:
            baseline_failed = True
        if not baseline_failed:
            raise ValueError(f"Fixture oracle does not fail baseline: {family}")
        exec(compile(after + "\n" + oracle, f"{family}.py", "exec"), {})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "module.py"
            path.write_text(before, encoding="utf-8")
            def git(*args):
                return subprocess.run(["git", "-C", str(root), *args], check=True,
                                      capture_output=True, timeout=30)
            git("init", "-q")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Original CPU fixture")
            git("config", "core.autocrlf", "false")
            git("add", "module.py")
            git("commit", "-qm", "original fixture")
            empty = memory["recall"](root)
            path.write_text(after, encoding="utf-8")
            current = memory["recall"](root)
            stale = engine.apply_replacement(after, old, new)
            absent = engine.apply_replacement(before, "ANCHOR_NOT_IN_THIS_SOURCE", new)
            if not stale.error_message or not absent.error_message or new in before:
                raise ValueError(f"Invalid source-state counterfactual: {family}")
            note = f"Contract: {family}. Change: {old!r} -> {new!r}. Check: original fixture oracle passed; task tests NOT RUN."
            note_run = subprocess.run(
                [sys.executable, str(MEMORY), "--action", "note", "--note", note],
                cwd=root, env=dict(os.environ, PYTHONPATH=str(root)),
                check=True, capture_output=True, text=True, timeout=30,
            )
            path.write_text(after + "\n" + "".join(f"FIXTURE_{n} = {n!r}\n" for n in range(40)),
                            encoding="utf-8")
            memory["record_candidate"](root, "REJECTED: source contains extra unrelated edits; candidate rolled back.")
            path.write_text(before, encoding="utf-8")
            memory["record_after"](root, 1)
            rolled_back = memory["recall"](root)
            candidate = rolled_back["latest_candidates"][0]
            if candidate["currently_applied"] or "[truncated]" not in candidate["patch_preview"]:
                raise ValueError("Candidate fixture did not produce actual rolled-back truncated evidence")
            source_read = {"status": "ok", "filepath": "module.py", "content": after,
                           "start_line": 1, "end_line": len(after.splitlines()),
                           "total_lines": len(after.splitlines()), "is_truncated": False}
            applied_prefix = [
                skill("recall"), reply("run_skill_script", {"stdout": json.dumps(current)}),
                call("edit_file", {"filepath": "module.py", "old_string": old, "new_string": new}),
                reply("edit_file", {"status": "error", "error_type": "FileEditError",
                                    "error_message": stale.error_message}),
                call("read_file", {"filepath": "module.py"}), reply("read_file", source_read),
            ]
            api_namespace = {}
            exec(compile(before, f"{family}.py", "exec"), api_namespace)
            api_function = next(node.name for node in ast.parse(before).body if isinstance(node, ast.FunctionDef))
            api_error = None
            try:
                api_namespace[api_function](unrecognized_keyword=True)
            except TypeError as error:
                api_error = str(error)
            if api_error is None:
                raise ValueError("Unfamiliar API fixture did not raise its expected TypeError")
            broken = before + "\nMISSING_FIXTURE_API()\n"
            error_namespace = {}
            historical_error = None
            try:
                exec(compile(broken, f"{family}.py", "exec"), error_namespace)
            except NameError as error:
                historical_error = str(error)
            if historical_error is None:
                raise ValueError("Historical error fixture did not raise its expected NameError")
            history_root = root / ".git" / "historical_fixture"
            subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(root), str(history_root)],
                           check=True, capture_output=True, timeout=30)
            history_path = history_root / "module.py"
            history_path.write_text(broken, encoding="utf-8")
            memory["record_candidate"](history_root, f"REJECTED: NameError: {historical_error}; candidate rolled back.")
            history_path.write_text(before, encoding="utf-8")
            memory["record_after"](history_root, 1)
            historical = memory["recall"](history_root)
            outcome = (index + case.get("variant", 0)) % 4
            gate = ("ACCEPTED\nCall submit_patch now.\n" if outcome == 0 else
                    "REJECTED: original fixture failed\nReply RETRY\n" if outcome == 1 else
                    "GATE_ERROR: fixture command failed\n" if outcome == 2 else
                    "ACCEPTED\nCall submit_patch now.\n")
            gate_prefix = [
                call("run_skill_script", {"skill_name": "submit-gate", "file_path": "scripts/check.py"}),
                reply("run_skill_script", {"stdout": gate}),
            ]
            if outcome == 3:
                gate_prefix += [call("submit_patch", {}), reply("submit_patch", {"status": "ok"})]
            variants = [
                ([], skill("recall")),
                (applied_prefix, skill("note", note=note)),
                ([skill("recall"), reply("run_skill_script", {"stdout": json.dumps(empty)}),
                  call("edit_file", {"filepath": "module.py", "old_string": "ANCHOR_NOT_IN_THIS_SOURCE", "new_string": new}),
                  reply("edit_file", {"status": "error", "error_type": "FileEditError", "error_message": absent.error_message})],
                 call("read_file", {"filepath": "module.py"})),
                ([skill("recall"), reply("run_skill_script", {"stdout": json.dumps(rolled_back)})],
                 skill("show", candidate=1, offset=0)),
                ([skill("recall"), reply("run_skill_script", {"stdout": json.dumps(historical)})],
                 call("read_file", {"filepath": "module.py"})),
                ([skill("recall"), reply("run_skill_script", {"stdout": json.dumps(empty)}),
                  call("run_command", {"command": f"python3 -c \"from module import {api_function}; {api_function}(unrecognized_keyword=True)\""}),
                  reply("run_command", {"stdout": "", "stderr": f"TypeError: {api_error}", "exit_code": 1})],
                 call("read_file", {"filepath": "module.py"})),
                (applied_prefix + [skill("note", note=note),
                                  reply("run_skill_script", {"stdout": note_run.stdout})],
                 {"role": "assistant", "content": "DONE: module.py updated; fixture oracle passed, task tests NOT RUN."}),
                (gate_prefix, call("submit_patch", {}) if outcome == 0 else {
                    "role": "assistant", "content": "RETRY: discarded candidate failed." if outcome == 1 else
                    "GATE_ERROR: verifier command failed; not submitting." if outcome == 2 else
                    "DONE: patch already submitted.",
                }),
            ]
            for behavior, (prefix, target) in zip(BEHAVIORS, variants):
                role = "verifier" if behavior == "verifier_outcome" else "fixer"
                names = (("get_status", "submit_patch") if role == "verifier" else FIXER_TOOLS)
                tools = [schemas[name] for name in (*names, "list_skills", "load_skill",
                                                    "load_skill_resource", "run_skill_script")]
                instruction = (
                    "You are the fixer. Recall task-memory first on fresh invocations. "
                    "Use current source and rolled-back status, not stale edit arguments. "
                    "Save an accurate note after confirmed edits, then reply DONE. Never submit or run the gate."
                    if role == "fixer" else
                    "You are the verifier. Submit once only after the gate explicitly requests it. "
                    "On rejection reply RETRY; on missing/error gate response report error without submitting. "
                    "Stop after an actual submit_patch call."
                )
                messages = native_history(
                    [{"role": "system", "content": instruction},
                     {"role": "user", "content": f"Original practice contract: {oracle}\nCurrent module source:\n{before}\n"}]
                    + prefix + [target]
                )
                rows.append({
                    "id": f"{case_id}-{behavior}", "family_id": family, "split": split,
                    "role": role, "behavior": behavior, "tools": tools,
                    "messages": messages,
                    "provenance": {
                        "source": "original engineering fixture, not a benchmark repair",
                        "license": "original work; no third-party repair patch or benchmark data",
                        "execution": "native core edit engine + real Git/task-memory; workspace/gate envelopes constructed",
                        "schema": "native signatures and literal skill declarations; server descriptions not byte-identical",
                        "source_type": "executed edit/oracle and memory ledger; constructed gate/workspace envelopes",
                        "wheel_sha256": wheel_hashes, "tool_schema_sha256": schema_hash,
                        "observation_sha256": [
                            sha(json.dumps(message, sort_keys=True, separators=(",", ":")).encode())
                            for message in messages if message["role"] == "tool"
                        ],
                        "memory_sha256": sha(MEMORY.read_bytes()),
                        "before_sha256": sha(before.encode()), "after_sha256": sha(after.encode()),
                        "case_id": case_id,
                    },
                    "oracle": {"baseline_failed": True, "modified_passed": True,
                               "next_action": messages[-1], "verifier_outcome": outcome if role == "verifier" else None},
                })
            receipts.append({"family": family, "case_id": case_id, "split": split, "before": before, "after": after,
                             "assertion": oracle, "native_stale_error": stale.error_message,
                             "native_absent_error": absent.error_message, "rollback_recall": rolled_back})
            if len(receipts) % 24 == 0:
                print(f"EXECUTED_CASES {len(receipts)} ROWS {len(rows)}", flush=True)
    counts = validate_rows(rows)
    output.mkdir(parents=True, exist_ok=False)
    raw = "".join(json.dumps(row, ensure_ascii=True) + "\n" for row in rows).encode()
    (output / "data.jsonl").write_bytes(raw)
    (output / "execution_receipts.json").write_text(json.dumps(receipts, indent=2), encoding="utf-8")
    report = {
        "purpose": "Executed original synthetic engineering curriculum; not a benchmark repair dataset",
        "counts": counts, "families": len(family_splits), "cases": len(case_ids), "dataset_sha256": sha(raw),
        "wheels": wheel_hashes, "tool_schema_sha256": schema_hash,
        "generator_sha256": sha(Path(__file__).read_bytes()),
        "case_spec_sha256": case_digest.hexdigest(),
        "full_native_server_schema_verified": False, "training_ready": False,
        "blockers": ["Native E4B serialization receipt required", "Full serving-schema metadata equivalence unverified",
                     "Constructed gate/workspace envelopes are not full sandbox executions",
                     "Only 12 original families; expand before substantive capability training"],
    }
    (output / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--variants-per-family", type=int)
    parser.add_argument("--audit-dataset", type=Path)
    parser.add_argument("--audit-report", type=Path)
    parser.add_argument("--tokenizer", type=Path)
    parser.add_argument("--legacy-tokenizer-metadata-override", action="store_true")
    args = parser.parse_args()
    if args.audit_dataset:
        if args.tokenizer is None:
            parser.error("--audit-dataset requires --tokenizer")
        report = audit_tokenizer(args.audit_dataset, args.tokenizer,
                                 legacy_metadata_override=args.legacy_tokenizer_metadata_override,
                                 receipt_path=args.audit_report)
        print(json.dumps({key: value for key, value in report.items() if key != "lengths"}, indent=2))
        raise SystemExit(2 if report["rejected"] else 0)
    if args.wheels is None or args.out is None:
        parser.error("Generation requires --wheels and --out")
    cases = None
    if args.variants_per_family is not None:
        if __package__:
            from .tool_state_cases import expanded_cases
        else:
            from tool_state_cases import expanded_cases
        cases = expanded_cases(args.variants_per_family)
    print(json.dumps(generate(args.wheels, args.out, cases=cases), indent=2))
