import copy

import pytest

from train import reconcile_reserved_source_benchmark_metadata as audit


PIN = "a" * 40


@pytest.fixture
def inputs():
    train_groups = [
        {
            "source_group_id": f"train/project-{index}",
            "effective_provisional_split": "train_development",
            "status": "provisional_unverified",
            "known_repository_aliases": [f"train/project-{index}"],
        }
        for index in range(7)
    ]
    train_groups[0]["known_repository_aliases"].append("legacy/humanize")
    train_groups.extend([
        {
            "source_group_id": f"eval/original-{index}",
            "effective_provisional_split": (
                "validation" if index < 2 else "decision_holdout"
            ),
            "status": "provisional_unverified",
            "known_repository_aliases": [f"eval/original-{index}"],
        }
        for index in range(6)
    ])
    train = {
        "format": "e4b-effective-source-reservation-amendment-v4",
        "groups": train_groups,
    }
    new_groups = [
        {
            "source_group_id": f"eval/new-{index}",
            "canonical_repository": f"eval/new-{index}",
            "reserved_split": "validation" if index < 2 else "decision_holdout",
            "known_repository_aliases": [f"eval/new-{index}"],
        }
        for index in range(6)
    ]
    evaluation = {
        "format": "prospective-replacement-source-reservation-v1",
        "new_source_groups": new_groups,
        "remaining_original_reservations": [
            {
                "source_group_id": f"eval/original-{index}",
                "reserved_split": "validation" if index < 2 else "decision_holdout",
            }
            for index in range(6)
        ],
        "excluded_original_groups": [],
    }
    aliases = [
        f"train/project-{index}" for index in range(7)
    ] + ["legacy/humanize"] + [
        f"eval/original-{index}" for index in range(6)
    ] + [
        f"eval/new-{index}" for index in range(6)
    ]
    benchmark = {
        "format": "revision_pinned_exact_repository_metadata_v1",
        "dataset": audit.DATASET,
        "revision": PIN,
        "results": [
            {
                "repository": name,
                "matching_rows": 2 if name == "legacy/humanize" else 0,
                "returned_rows": 0,
                "length": 0,
                "partial": False,
                "response_revision": PIN,
                "exact_name_benchmark_member": name == "legacy/humanize",
            }
            for name in sorted(aliases)
        ],
        "benchmark_positive_repositories": ["legacy/humanize"],
        "source_eligibility_established": False,
        "all_benchmark_clearance": False,
        "training_ready": False,
    }
    return train, evaluation, benchmark


def test_reconciles_reserved_aliases_and_keeps_train_hits_separate(inputs):
    result = audit.reconcile(*inputs)
    assert result["counts"] == {
        "train_development_groups": 7,
        "train_development_aliases": 8,
        "validation_groups": 4,
        "decision_holdout_groups": 8,
        "prospective_evaluation_aliases": 12,
        "queried_aliases": 20,
        "exact_name_matches": 1,
        "prospective_evaluation_exact_name_matches": 0,
    }
    assert result["training_exact_name_matches"] == ["legacy/humanize"]
    assert result["prospective_evaluation_exact_name_matches"] == []
    assert result["evaluation_groups_eligible"] is False
    assert result["decision_groups_sealed"] is False


def test_missing_alias_or_answer_rows_fails_closed(inputs):
    train, evaluation, benchmark = copy.deepcopy(inputs)
    benchmark["results"].pop()
    with pytest.raises(ValueError, match="omitted reserved aliases"):
        audit.reconcile(train, evaluation, benchmark)

    train, evaluation, benchmark = copy.deepcopy(inputs)
    benchmark["results"][0]["returned_rows"] = 1
    with pytest.raises(ValueError, match="not pinned and count-only"):
        audit.reconcile(train, evaluation, benchmark)


def test_eval_benchmark_hit_is_reported_as_blocking_not_qualification(inputs):
    train, evaluation, benchmark = copy.deepcopy(inputs)
    result = next(row for row in benchmark["results"] if row["repository"] == "eval/new-0")
    result["matching_rows"] = 4
    result["exact_name_benchmark_member"] = True
    benchmark["benchmark_positive_repositories"] = ["eval/new-0", "legacy/humanize"]
    assessment = audit.reconcile(train, evaluation, benchmark)
    assert assessment["status"] == "prospective_evaluation_benchmark_hits_found"
    assert assessment["prospective_evaluation_exact_name_matches"] == ["eval/new-0"]
    assert assessment["evaluation_groups_eligible"] is False


def test_cross_split_alias_and_invalid_original_reservation_fail(inputs):
    train, evaluation, benchmark = copy.deepcopy(inputs)
    evaluation["new_source_groups"][0]["known_repository_aliases"].append(
        "train/project-0"
    )
    benchmark["results"].append({
        "repository": "duplicate/extra",
        "matching_rows": 0,
        "returned_rows": 0,
        "length": 0,
        "partial": False,
        "response_revision": PIN,
        "exact_name_benchmark_member": False,
    })
    with pytest.raises(ValueError, match="Known alias collision"):
        audit.reconcile(train, evaluation, benchmark)

    train, evaluation, benchmark = copy.deepcopy(inputs)
    evaluation["remaining_original_reservations"][0]["reserved_split"] = "decision_holdout"
    with pytest.raises(ValueError, match="conflicts with ledger"):
        audit.reconcile(train, evaluation, benchmark)
