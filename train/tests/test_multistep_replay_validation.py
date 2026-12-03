import copy
import json

import pytest

from train.build_repair_decision_data import json_bytes
from train.multistep_replay_validation import validate_linked_decisions
from train.tool_state_data import call, native_history, reply, sha


def fixture():
    tools = [
        {"type": "function", "function": {
            "name": name, "parameters": {
                "type": "object",
                "properties": {field: {"type": "string"} for field in fields},
                "required": fields,
            },
        }}
        for name, fields in (("read_file", ["filepath"]),
                             ("edit_file", ["filepath", "old_string", "new_string"]))
    ]
    reads = [{"status": "ok", "filepath": "source.py", "is_truncated": False, "content": content}
             for content in ("before", "after")]
    edited = {"status": "ok", "diff": "changed"}
    history = [{"role": "system", "content": "Repair"}, {"role": "user", "content": "Issue"}]
    rows = []
    steps = []
    states = ["1" * 64, "2" * 64, "3" * 64]
    for index in range(2):
        history += [call("read_file", {"filepath": "source.py"}), reply("read_file", reads[index])]
        target = call("edit_file", {"filepath": "source.py",
                                    "old_string": reads[index]["content"], "new_string": "fixed"})
        rows.append({
            "id": f"step-{index}", "family_id": "example", "source_group": "example/project",
            "split": "train", "role": "fixer", "tools": tools,
            "source_test_manifest_sha256": states[index], "provenance": {"step": index + 1},
            "messages": native_history([*history, target]),
        })
        steps.append({
            "step": index + 1, "pre_source_test_manifest_sha256": states[index],
            "post_source_test_manifest_sha256": states[index + 1],
            "read_response_sha256": sha(json_bytes(reads[index])),
            "edit_response_sha256": sha(json_bytes(edited)),
        })
        history += [target, reply("edit_file", edited)]
    return rows, steps


def test_linked_decisions_accept_actual_order_and_receipts():
    rows, steps = fixture()
    validate_linked_decisions(rows, steps)


@pytest.mark.parametrize("mutation", ["history", "read", "edit", "state", "family"])
def test_rejects_broken_continuity(mutation):
    rows, steps = copy.deepcopy(fixture())
    if mutation == "history":
        rows[1]["messages"][1]["content"] = "Different issue"
    elif mutation == "read":
        rows[1]["messages"][-2]["content"] = '{"status": "ok", "content": "fabricated"}'
    elif mutation == "edit":
        rows[1]["messages"][len(rows[0]["messages"])]["content"] = '{"status": "ok", "diff": "fabricated"}'
    elif mutation == "state":
        steps[0]["post_source_test_manifest_sha256"] = "4" * 64
    else:
        rows[1]["family_id"] = "other"
    with pytest.raises(ValueError):
        validate_linked_decisions(rows, steps)


@pytest.mark.parametrize("mutation", ["wrong-observed-file", "wrong-target-file", "invisible-anchor", "truncated"])
def test_rejects_unusable_source_evidence_even_with_matching_receipt(mutation):
    rows, steps = copy.deepcopy(fixture())
    row = rows[1]
    observed = json.loads(row["messages"][-2]["content"])
    if mutation == "wrong-observed-file":
        observed["filepath"] = "other.py"
    elif mutation == "wrong-target-file":
        row["messages"][-1]["tool_calls"][0]["function"]["arguments"]["filepath"] = "other.py"
    elif mutation == "invisible-anchor":
        observed["content"] = "unrelated text"
    else:
        observed["is_truncated"] = True
    row["messages"][-2]["content"] = json.dumps(observed)
    steps[1]["read_response_sha256"] = sha(json_bytes(observed))
    with pytest.raises(ValueError):
        validate_linked_decisions(rows, steps)
