import pytest

from train import preflight_validation_source_reservation_20261124 as preflight


def fixture_inputs():
    groups = []
    for index in range(7):
        source_id = f"train/group-{index}"
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": "train_development",
            "status": "provisional_unverified",
            "known_repository_aliases": [source_id],
        })
    for index in range(3):
        source_id = f"original/validation-{index}"
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": "validation",
            "status": "provisional_unverified",
            "known_repository_aliases": [source_id],
        })
    for index in range(8):
        source_id = f"original/decision-{index}"
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": "decision_holdout",
            "status": "provisional_unverified",
            "known_repository_aliases": [source_id],
        })
    for index in range(2):
        source_id = f"quarantine/group-{index}"
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": None,
            "status": "quarantined",
            "known_repository_aliases": [source_id],
        })
    train_reservation = {
        "format": "e4b-effective-source-reservation-amendment-v4",
        "groups": groups,
        "quarantined_group_ids": ["quarantine/group-0", "quarantine/group-1"],
    }

    new_groups = []
    for index in range(2):
        source_id = f"replacement/validation-{index}"
        new_groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "reserved_split": "validation",
            "known_repository_aliases": [source_id],
        })
    for index in range(4):
        source_id = f"replacement/decision-{index}"
        new_groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "reserved_split": "decision_holdout",
            "known_repository_aliases": [source_id],
        })
    evaluation_reservation = {
        "format": "prospective-replacement-source-reservation-v1",
        "new_source_groups": new_groups,
        "remaining_original_reservations": [
            {"source_group_id": "original/validation-0", "reserved_split": "validation"},
            {"source_group_id": "original/validation-1", "reserved_split": "validation"},
            *[
                {"source_group_id": f"original/decision-{index}",
                 "reserved_split": "decision_holdout"}
                for index in range(4)
            ],
        ],
        "excluded_original_groups": [
            "original/validation-2",
            *[f"original/decision-{index}" for index in range(4, 8)],
        ],
    }
    training_replacement = {"source_groups": ["train/group-0", "train/group-1", "train/group-2"]}

    evaluation_rows = []
    expected_groups = [
        ("original/validation-0", "validation"),
        ("original/validation-1", "validation"),
        ("original/decision-0", "decision"),
        ("original/decision-1", "decision"),
        ("original/decision-2", "decision"),
        ("original/decision-3", "decision"),
        ("replacement/validation-0", "validation"),
        ("replacement/validation-1", "validation"),
        *[(f"replacement/decision-{index}", "decision") for index in range(4)],
    ]
    for repository, split in expected_groups:
        evaluation_rows.append({
            "requested": repository,
            "prospective_split": split,
            "eligible": False,
            "sealed": False,
        })
    metadata = {
        "status": "metadata_only_not_eligible_not_sealed",
        "repositories": evaluation_rows,
    }
    return train_reservation, evaluation_reservation, training_replacement, metadata


def run_preflight(inputs, requested, qualification_records=None):
    return preflight.preflight(*inputs, [requested], qualification_records)


def test_reconciles_original_replacement_and_excluded_reservations():
    inputs = fixture_inputs()
    training, evaluation, excluded = preflight.reconcile_reservations(*inputs[:3])
    assert len(training) == 7
    assert sum(group["reserved_split"] == "validation" for group in evaluation.values()) == 4
    assert sum(group["reserved_split"] == "decision_holdout" for group in evaluation.values()) == 8
    assert len(excluded) == 7


@pytest.mark.parametrize(
    "group,reason",
    [
        ("original/validation-2", "excluded_group"),
        ("train/group-0", "train_development_group"),
        ("original/decision-0", "decision_holdout_group"),
        ("unknown/group", "unknown_group"),
        ("replacement/validation-0", "eligible_false"),
    ],
)
def test_rejects_excluded_train_decision_unknown_and_ineligible_groups(group, reason):
    result = run_preflight(fixture_inputs(), group)
    assert result["status"] == "blocked"
    assert result["results"][0]["reason"] == reason
    assert result["source_eligibility_granted_by_preflight"] is False
    assert result["sealed_answers_read"] is False


def test_metadata_eligible_true_without_full_gate_receipt_is_not_authoritative():
    inputs = fixture_inputs()
    inputs[3]["repositories"][6]["eligible"] = True
    result = run_preflight(inputs, "replacement/validation-0")
    assert result["results"][0]["reason"] == "full_gate_qualification_receipt_required"
    assert result["results"][0]["preflight_passed"] is False


def test_full_gate_receipt_allows_only_acquisition_preflight_not_eligibility_grant():
    inputs = fixture_inputs()
    inputs[3]["repositories"][6]["eligible"] = True
    record = {
        "format": preflight.QUALIFICATION_FORMAT,
        "status": "qualified_source_group",
        "source_group_id": "replacement/validation-0",
        "eligible": True,
        "metadata_only": False,
        "gate_evidence": {
            gate: {"passed": True, "receipt_sha256": "a" * 64}
            for gate in preflight.REQUIRED_GATES
        },
    }
    result = run_preflight(
        inputs, "replacement/validation-0", {"replacement/validation-0": record}
    )
    assert result["status"] == "passed_for_source_acquisition"
    assert result["results"][0]["preflight_passed"] is True
    assert result["source_eligibility_granted_by_preflight"] is False
    assert "eligible" not in result


def test_incomplete_original_reconciliation_and_alias_collision_fail_closed():
    inputs = fixture_inputs()
    inputs[1]["excluded_original_groups"].remove("original/validation-2")
    with pytest.raises(ValueError, match="not fully reconciled"):
        preflight.reconcile_reservations(*inputs[:3])

    inputs = fixture_inputs()
    inputs[1]["new_source_groups"][0]["known_repository_aliases"].append("train/group-0")
    with pytest.raises(ValueError, match="alias collision"):
        preflight.reconcile_reservations(*inputs[:3])


def test_changed_split_or_missing_metadata_group_fails_closed():
    inputs = fixture_inputs()
    inputs[1]["remaining_original_reservations"][0]["reserved_split"] = "decision_holdout"
    with pytest.raises(ValueError, match="conflicts with ledger"):
        preflight.reconcile_reservations(*inputs[:3])

    inputs = fixture_inputs()
    inputs[3]["repositories"].pop()
    with pytest.raises(ValueError, match="cover exactly"):
        run_preflight(inputs, "replacement/validation-0")


def test_qualification_requires_all_non_metadata_gate_hashes():
    inputs = fixture_inputs()
    inputs[3]["repositories"][6]["eligible"] = True
    record = {
        "format": preflight.QUALIFICATION_FORMAT,
        "status": "qualified_source_group",
        "source_group_id": "replacement/validation-0",
        "eligible": True,
        "metadata_only": False,
        "gate_evidence": {
            gate: {"passed": True, "receipt_sha256": "b" * 64}
            for gate in preflight.REQUIRED_GATES
        },
    }
    record["gate_evidence"].pop("prior_exposure")
    result = run_preflight(
        inputs, "replacement/validation-0", {"replacement/validation-0": record}
    )
    assert result["results"][0]["reason"] == "full_gate_qualification_receipt_required"

