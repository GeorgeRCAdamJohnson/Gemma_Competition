"""Structural checks for linked, development-only edit decisions."""

import json
import re

from .build_repair_decision_data import json_bytes
from .tool_state_data import sha, validate_native_rows


def validate_linked_decisions(rows, steps):
    """Validate recorded continuity; these checks do not prove execution fidelity."""
    validate_native_rows(rows)
    if not rows or len(rows) != len(steps):
        raise ValueError("Expected one receipt for each decision")
    first = rows[0]
    for index, (row, step) in enumerate(zip(rows, steps)):
        if any(row[key] != first[key] for key in ("family_id", "source_group", "split", "role", "tools")):
            raise ValueError("Linked decisions disagree on family, split, role or tools")
        if step["step"] != index + 1 or row["provenance"]["step"] != index + 1:
            raise ValueError("Decision steps must be consecutive")
        for key in ("pre_source_test_manifest_sha256", "post_source_test_manifest_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", step[key]):
                raise ValueError(f"Invalid manifest hash: {key}")
        if row["source_test_manifest_sha256"] != step["pre_source_test_manifest_sha256"]:
            raise ValueError("Decision and receipt state do not match")
        messages = row["messages"]
        calls = messages[-1].get("tool_calls", [])
        if len(calls) != 1 or calls[0]["function"]["name"] != "edit_file":
            raise ValueError("Expected one edit_file target")
        target = calls[0]["function"]["arguments"]
        observation = messages[-2]
        if observation.get("role") != "tool" or observation.get("name") != "read_file":
            raise ValueError("Expected a read_file observation before the edit")
        read_calls = messages[-3].get("tool_calls", []) if len(messages) >= 3 else []
        if len(read_calls) != 1 or read_calls[0]["function"]["name"] != "read_file":
            raise ValueError("Expected one read_file call before the observation")
        read_args = read_calls[0]["function"]["arguments"]
        try:
            observed = json.loads(observation["content"])
        except (KeyError, json.JSONDecodeError) as error:
            raise ValueError("Invalid read_file observation") from error
        if (not isinstance(observed, dict) or observed.get("status") != "ok"
                or sha(json_bytes(observed)) != step["read_response_sha256"]):
            raise ValueError("Read observation does not match its receipt")
        filepath = target.get("filepath")
        anchor = target.get("old_string")
        content = observed.get("content")
        if (not isinstance(filepath, str) or not filepath or read_args.get("filepath") != filepath
                or observed.get("filepath") != filepath):
            raise ValueError("Read and edit paths do not match")
        if (observed.get("is_truncated") is not False or not isinstance(content, str)
                or not isinstance(anchor, str) or not anchor):
            raise ValueError("Missing or truncated source observation")
        visible_anchor = anchor.replace("\r\n", "\n").rstrip("\n")
        if not visible_anchor or visible_anchor not in content.replace("\r\n", "\n"):
            raise ValueError("Edit anchor is not visible in the source observation")
        if index:
            prior = rows[index - 1]
            prior_step = steps[index - 1]
            prefix = prior["messages"]
            if messages[:len(prefix)] != prefix or len(messages) <= len(prefix):
                raise ValueError("Decision history does not continue the preceding target")
            edit_reply = messages[len(prefix)]
            preceding_call = prefix[-1]["tool_calls"][0]
            if (edit_reply.get("role") != "tool" or edit_reply.get("name") != "edit_file"
                    or edit_reply.get("tool_call_id") != preceding_call["id"]):
                raise ValueError("Missing preceding edit response")
            try:
                result = json.loads(edit_reply["content"])
            except (KeyError, json.JSONDecodeError) as error:
                raise ValueError("Invalid edit response") from error
            if (not isinstance(result, dict) or result.get("status") != "ok"
                    or sha(json_bytes(result)) != prior_step["edit_response_sha256"]):
                raise ValueError("Edit response does not match its receipt")
            if prior_step["post_source_test_manifest_sha256"] != step["pre_source_test_manifest_sha256"]:
                raise ValueError("Intermediate state hashes disagree")
