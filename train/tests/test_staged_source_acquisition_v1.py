import hashlib
import json
from pathlib import Path

import pytest

from train import staged_source_acquisition_v1 as staged


ROOT = Path("test-evidence-root").resolve()


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def approval_receipt():
    return {
        "format": "staged-source-acquisition-authorization-v1",
        "authority": "explicit_user_response_to_structured_approval",
        "user_response": {
            "authorize_staged_acquisition": True,
            "cpu_batch_capacity": "four_workers_two_hours",
        },
        "authorized_changes": {
            "separately_versioned_source_first_acquisition_guard": True,
            "evidence_backed_replacement_reservations": True,
            "isolated_validation_candidate_acquisition_after_source_checks": True,
            "isolated_sealed_decision_candidate_acquisition_after_source_checks": True,
        },
        "resource_limits": {
            "maximum_cpu_workers": 4,
            "maximum_seconds_per_worker": 7200,
            "planned_roles": sorted(staged.ROLE_SPLITS),
        },
        "unchanged_requirements": {
            **staged.REQUIRED_FLOORS,
            "full_candidate_revision_and_third_party_licensing": True,
            "frozen_harness_image_policy_and_replay": True,
            "oracle_and_semantic_family_admission": True,
            "source_group_disjointness": True,
            "held_out_answers_isolated_from_training": True,
            "known_exclusions_and_quarantines_retained": True,
        },
        "gpu_authorized": False,
        "model_training_authorized": False,
        "optimizer_probe_authorized": False,
        "serving_validation_authorized": False,
        "eligibility_granted_by_this_record": False,
        "sealing_granted_by_this_record": False,
    }


def fixture(role="training_data_a", source_group_id="train/project-0",
            collision=False, blocked_alias=False, evaluation_amendment=False):
    store = {}
    approval = approval_receipt()
    approval_sha = hashlib.sha256(json_bytes(approval)).hexdigest()

    def put_json(path, value):
        data = json_bytes(value)
        store[path] = data
        return {"path": path, "sha256": hashlib.sha256(data).hexdigest()}

    def put_file(path, content):
        store[path] = content
        return hashlib.sha256(content).hexdigest()

    groups = []
    for index in range(7):
        source_id = "train/project-0" if index == 0 else f"train/project-{index}"
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": "train_development",
            "status": "provisional_unverified",
            "known_repository_aliases": [source_id],
        })
    for index in range(4):
        source_id = (
            "python-trio/sniffio" if blocked_alias and index == 0
            else f"eval/validation-{index}"
        )
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": "validation",
            "status": "provisional_unverified",
            "known_repository_aliases": [source_id],
        })
    for index in range(8):
        source_id = f"eval/decision-{index}"
        groups.append({
            "source_group_id": source_id,
            "canonical_repository": source_id,
            "effective_provisional_split": "decision_holdout",
            "status": "provisional_unverified",
            "known_repository_aliases": [source_id],
        })
    if collision:
        groups[7]["known_repository_aliases"].append("train/project-0")

    effective = {
        "format": "e4b-effective-source-reservation-amendment-v4",
        "groups": groups,
        "quarantined_group_ids": [],
    }
    effective_path = "Outputs/reservations/effective.json"
    effective_ref = put_json(effective_path, effective)
    remaining = [
        {
            "source_group_id": group["source_group_id"],
            "reserved_split": group["effective_provisional_split"],
        }
        for group in groups[7:]
    ]
    evaluation = {
        "format": (
            "prospective-replacement-source-reservation-v2"
            if evaluation_amendment
            else "prospective-replacement-source-reservation-v1"
        ),
        "remaining_original_reservations": remaining,
        "excluded_original_groups": [],
        "new_source_groups": [],
    }
    if evaluation_amendment:
        evaluation["remaining_original_reservations"] = [
            row for row in remaining
            if row["source_group_id"] != "eval/validation-3"
        ]
        evaluation["excluded_original_groups"] = ["eval/validation-3"]
        evaluation["new_source_groups"] = [{
            "source_group_id": "eval/replacement-validation",
            "canonical_repository": "eval/replacement-validation",
            "reserved_split": "validation",
            "known_repository_aliases": ["eval/replacement-validation"],
        }]
        previous_evaluation = put_json(
            "Outputs/reservations/evaluation-v1.json",
            {"format": "prospective-replacement-source-reservation-v1"},
        )
        evaluation.update({
            "supersedes_for_effective_use": {
                "relative_path": "evaluation-v1.json",
                "sha256": previous_evaluation["sha256"],
            },
            "effective_ledger_path": effective_path,
            "effective_ledger_sha256": effective_ref["sha256"],
            "authorization_receipt_sha256": approval_sha,
        })
    evaluation_ref = put_json("Outputs/reservations/evaluation.json", evaluation)
    previous_training = put_json(
        "Outputs/reservations/replacement-training-v1.json",
        {"format": "prospective_replacement_training_reservation_v1"},
    )
    replacement = {
        "format": "prospective_replacement_training_reservation_v2",
        "supersedes_for_effective_use": {
            "relative_path": "replacement-training-v1.json",
            "sha256": previous_training["sha256"],
        },
        "effective_ledger_path": effective_path,
        "effective_ledger_sha256": effective_ref["sha256"],
        "authorization_receipt_sha256": approval_sha,
        "source_groups": ["train/project-0"],
    }
    replacement_ref = put_json("Outputs/reservations/replacement-training.json", replacement)

    if blocked_alias:
        source_group_id = "python-trio/sniffio"
        role = "validation"
    if role == "validation" and source_group_id == "train/project-0":
        source_group_id = "eval/validation-0"
    if role == "sealed_decision":
        source_group_id = "eval/decision-0"

    canonical = source_group_id
    aliases = [source_group_id]
    revision = "a" * 40
    source_root = "source-checkouts/source-project"
    lineage = {
        "format": "staged-source-lineage-record-v1",
        "source_group_id": source_group_id,
        "canonical_repository": canonical,
        "known_repository_aliases": aliases,
        "unresolved_known_collisions": [],
        "known_related_authored_lineages": [],
        "unresolved_related_authored_lineages": [],
        "scope": {
            "kind": "finite",
            "checked_metadata_sources": ["pinned repository metadata", "reserved alias ledger"],
            "known_alias_universe_complete": True,
            "global_negative_claim": False,
        },
    }
    lineage_ref = put_json("Outputs/source-evidence/lineage.json", lineage)
    revision_doc = {
        "format": "staged-source-revision-record-v1",
        "source_group_id": source_group_id,
        "canonical_repository": canonical,
        "resolved_git_revision": revision,
        "resolution_method": "pinned_git_commit",
        "tree_sha": "d" * 40,
    }
    revision_ref = put_json("Outputs/source-evidence/revision.json", revision_doc)

    legal_files = []
    for name, content in (
        ("LICENSE", b"Copyright 2026\nMIT License\n"),
        ("NOTICE.md", b"Source notice\n"),
    ):
        digest = put_file(f"{source_root}/{name}", content)
        legal_files.append({"path": name, "sha256": digest})
    inventory = {
        "format": "staged-source-license-inventory-v1",
        "source_group_id": source_group_id,
        "pinned_revision": revision,
        "tree_sha": "d" * 40,
        "tracked_paths": ["LICENSE", "NOTICE.md", "src/module.py"],
        "legal_files": legal_files,
    }
    inventory_ref = put_json("Outputs/source-evidence/license-inventory.json", inventory)

    dataset_revision = staged.BENCHMARK_REVISION
    benchmark = {
        "format": "revision_pinned_exact_repository_metadata_v1",
        "dataset": staged.BENCHMARK_DATASET,
        "config": staged.BENCHMARK_CONFIG,
        "split": staged.BENCHMARK_SPLIT,
        "revision": dataset_revision,
        "scope": {
            "kind": "finite",
            "target": "canonical_and_recorded_aliases_only",
            "global_negative_claim": False,
        },
        "revision_resolution": {
            "response_revision": dataset_revision,
            "response_sha256": "c" * 64,
        },
        "results": [{
            "repository": source_group_id,
            "matching_rows": 0,
            "returned_rows": 0,
            "length": 0,
            "partial": False,
            "response_revision": dataset_revision,
            "exact_name_benchmark_member": False,
        }],
        "benchmark_positive_repositories": [],
    }
    benchmark_ref = put_json("Outputs/source-evidence/benchmark.json", benchmark)

    exposure_support = {
        "format": "staged-prior-exposure-support-v1",
        "source_group_id": source_group_id,
        "scope_id": "finite-corpus-screen-v1",
        "artifacts_checked": 2,
        "known_answer_matches": 0,
        "answer_content_accessed": False,
    }
    exposure_support_ref = put_json(
        "Outputs/source-evidence/prior-exposure-support.json", exposure_support
    )
    exposure = {
        "format": "staged-finite-prior-exposure-record-v1",
        "source_group_id": source_group_id,
        "scope": {
            "kind": "finite",
            "scope_id": "finite-corpus-screen-v1",
            "checked_artifact_classes": ["prior source metadata", "known corpus manifests"],
            "checked_artifact_count": 2,
            "global_negative_claim": False,
        },
        "outcome": "no_known_answer_exposure_in_scope",
        "findings": [],
        "supporting_records": [exposure_support_ref],
    }
    exposure_ref = put_json("Outputs/source-evidence/prior-exposure.json", exposure)

    evidence = {
        "format": staged.FORMAT,
        "source_group_id": source_group_id,
        "acquisition_role": role,
        "pinned_revision": revision,
        "source_root": source_root,
        "reservation_snapshots": {
            "effective_train_reservation": effective_ref,
            "prospective_evaluation_reservation": evaluation_ref,
            "replacement_training_reservation": replacement_ref,
        },
        "lineage_record": lineage_ref,
        "revision_record": revision_ref,
        "license_inventory_record": inventory_ref,
        "benchmark_metadata_record": benchmark_ref,
        "prior_exposure_record": exposure_ref,
    }

    def read_bytes(path):
        key = path.relative_to(ROOT).as_posix()
        return store[key]

    return evidence, approval, approval_sha, store, read_bytes


def run(evidence, approval, approval_sha, read_bytes):
    return staged.authorize_staged_acquisition(
        evidence,
        approval,
        authorization_sha256=approval_sha,
        root=ROOT,
        read_bytes=read_bytes,
    )


def test_valid_training_acquisition_certificate_is_role_bound_and_not_admission():
    evidence, approval, approval_sha, _, read_bytes = fixture()
    certificate = run(evidence, approval, approval_sha, read_bytes)
    assert certificate["status"] == "source_checks_passed_candidate_acquisition_authorized"
    assert certificate["acquisition_role"] == "training_data_a"
    assert certificate["reserved_split"] == "train_development"
    assert certificate["isolated_cpu_candidate_acquisition_authorized"] is True
    assert certificate["acquisition_performed"] is False
    assert certificate["eligible"] is certificate["sealed"] is False
    assert certificate["admitted"] is certificate["training_ready"] is False
    assert certificate["sealed_answers_read"] is False
    assert certificate["resource_limits"]["gpu_authorized"] is False
    assert certificate["unchanged_admission_floors"] == staged.REQUIRED_FLOORS


def test_valid_validation_certificate_is_separate_from_train_acquisition():
    evidence, approval, approval_sha, _, read_bytes = fixture(
        role="validation", source_group_id="eval/validation-0"
    )
    certificate = run(evidence, approval, approval_sha, read_bytes)
    assert certificate["format"] == "role-bound-source-acquisition-certificate-v1"
    assert certificate["acquisition_role"] == "validation"
    assert certificate["reserved_split"] == "validation"
    assert certificate["isolated_cpu_candidate_acquisition_authorized"] is True
    assert certificate["eligible"] is certificate["sealed"] is False


def test_valid_sealed_decision_certificate_never_reads_or_seals_answers():
    evidence, approval, approval_sha, _, read_bytes = fixture(
        role="sealed_decision", source_group_id="eval/decision-0"
    )
    certificate = run(evidence, approval, approval_sha, read_bytes)
    assert certificate["acquisition_role"] == "sealed_decision"
    assert certificate["reserved_split"] == "decision_holdout"
    assert certificate["isolated_cpu_candidate_acquisition_authorized"] is True
    assert certificate["sealed_answers_read"] is False
    assert certificate["heldout_answers_acquired"] is False
    assert certificate["sealed"] is False


@pytest.mark.parametrize(
    "receipt,receipt_hash",
    [
        (None, None),
        ({"format": "staged-source-acquisition-authorization-v1"}, None),
    ],
)
def test_missing_or_changed_approval_receipt_fails_closed(receipt, receipt_hash):
    evidence, _, _, _, read_bytes = fixture()
    with pytest.raises(ValueError, match="(?i)approval receipt"):
        staged.authorize_staged_acquisition(
            evidence, receipt, authorization_sha256=receipt_hash,
            root=ROOT, read_bytes=read_bytes,
        )


def test_approval_receipt_hash_must_match_its_content():
    evidence, approval, _, _, read_bytes = fixture()
    with pytest.raises(ValueError, match="Approval receipt hash changed"):
        staged.authorize_staged_acquisition(
            evidence, approval, authorization_sha256="0" * 64,
            root=ROOT, read_bytes=read_bytes,
        )


def test_stale_reservation_hash_is_rejected():
    evidence, approval, approval_sha, store, read_bytes = fixture()
    ref = evidence["reservation_snapshots"]["replacement_training_reservation"]
    replacement = json.loads(store[ref["path"]])
    replacement["effective_ledger_sha256"] = "0" * 64
    changed = json_bytes(replacement)
    store[ref["path"]] = changed
    ref["sha256"] = hashlib.sha256(changed).hexdigest()
    with pytest.raises(ValueError, match="stale against the effective ledger"):
        run(evidence, approval, approval_sha, read_bytes)


def test_new_evaluation_reservation_requires_pinned_old_record_and_approval():
    evidence, approval, approval_sha, store, read_bytes = fixture(
        evaluation_amendment=True
    )
    run(evidence, approval, approval_sha, read_bytes)

    ref = evidence["reservation_snapshots"]["prospective_evaluation_reservation"]
    amended = json.loads(store[ref["path"]])
    amended["authorization_receipt_sha256"] = "0" * 64
    changed = json_bytes(amended)
    store[ref["path"]] = changed
    ref["sha256"] = hashlib.sha256(changed).hexdigest()
    with pytest.raises(ValueError, match="exact approval receipt pin"):
        run(evidence, approval, approval_sha, read_bytes)


def test_alias_related_reservation_collision_is_rejected():
    evidence, approval, approval_sha, _, read_bytes = fixture(collision=True)
    with pytest.raises(ValueError, match="Known source alias collision"):
        run(evidence, approval, approval_sha, read_bytes)


def test_known_quarantine_and_exclusion_cannot_be_overridden_by_zero_rows():
    evidence, approval, approval_sha, _, read_bytes = fixture(blocked_alias=True)
    with pytest.raises(ValueError, match="Known quarantined or excluded"):
        run(evidence, approval, approval_sha, read_bytes)


def test_source_evidence_cannot_claim_eligibility():
    evidence, approval, approval_sha, _, read_bytes = fixture()
    evidence["eligible"] = True
    with pytest.raises(ValueError, match="cannot grant eligible"):
        run(evidence, approval, approval_sha, read_bytes)


def test_changed_support_record_is_detected_by_content_hash():
    evidence, approval, approval_sha, store, read_bytes = fixture()
    store["source-checkouts/source-project/LICENSE"] += b"modified"
    with pytest.raises(ValueError, match="empty or changed"):
        run(evidence, approval, approval_sha, read_bytes)


def test_arbitrary_pinned_benchmark_revision_is_rejected():
    evidence, approval, approval_sha, store, read_bytes = fixture()
    ref = evidence["benchmark_metadata_record"]
    benchmark = json.loads(store[ref["path"]])
    benchmark["revision"] = "b" * 40
    benchmark["revision_resolution"]["response_revision"] = "b" * 40
    for row in benchmark["results"]:
        row["response_revision"] = "b" * 40
    changed = json_bytes(benchmark)
    store[ref["path"]] = changed
    ref["sha256"] = hashlib.sha256(changed).hexdigest()
    with pytest.raises(ValueError, match="not pinned to the authorized"):
        run(evidence, approval, approval_sha, read_bytes)


@pytest.mark.parametrize(
    "related",
    [
        "davidhalter/parso",
        "davidhalter/jedi",
        "gpxpy/gpxpy",
        "python-trio/sniffio",
        "pypa/pyproject-hooks",
        "pypa/build",
    ],
)
def test_known_excluded_related_authored_lineage_is_rejected(related):
    evidence, approval, approval_sha, store, read_bytes = fixture()
    ref = evidence["lineage_record"]
    lineage = json.loads(store[ref["path"]])
    lineage["known_related_authored_lineages"] = [related]
    changed = json_bytes(lineage)
    store[ref["path"]] = changed
    ref["sha256"] = hashlib.sha256(changed).hexdigest()
    with pytest.raises(ValueError, match="Known quarantined or excluded"):
        run(evidence, approval, approval_sha, read_bytes)


def test_cross_split_known_authored_lineage_blocks_validation_certificate():
    evidence, approval, approval_sha, store, read_bytes = fixture(
        role="validation", source_group_id="eval/validation-0"
    )
    ref = evidence["lineage_record"]
    lineage = json.loads(store[ref["path"]])
    lineage["known_related_authored_lineages"] = ["train/project-0"]
    changed = json_bytes(lineage)
    store[ref["path"]] = changed
    ref["sha256"] = hashlib.sha256(changed).hexdigest()
    with pytest.raises(ValueError, match="belongs to another reserved source group"):
        run(evidence, approval, approval_sha, read_bytes)


def test_evaluation_certificate_cannot_be_relabelled_for_training_lane():
    evidence, approval, approval_sha, _, read_bytes = fixture(
        role="validation", source_group_id="eval/validation-0"
    )
    evidence["acquisition_role"] = "training_data_a"
    with pytest.raises(ValueError, match="not in the explicitly reserved training lane"):
        run(evidence, approval, approval_sha, read_bytes)
