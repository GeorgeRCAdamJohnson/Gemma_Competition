"""Authorize role-bound source-first candidate acquisition without granting eligibility."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from . import preflight_validation_source_reservation_20261124 as reservations


ROOT = Path(__file__).resolve().parents[1]
APPROVAL_PATH = (
    ROOT / "Outputs" / "staged-source-acquisition-authorization-20261124-v1"
    / "approval.json"
)
FORMAT = "staged-source-acquisition-evidence-v1"
CERTIFICATE_FORMAT = "role-bound-source-acquisition-certificate-v1"
BENCHMARK_DATASET = "nebius/SWE-rebench"
BENCHMARK_CONFIG = "default"
BENCHMARK_SPLIT = "test"
BENCHMARK_REVISION = "89cdfbab4ab1bd8f5a658bb212d1b63624f4f881"
ROLE_SPLITS = {
    "training_data_a": "train_development",
    "training_data_b": "train_development",
    "validation": "validation",
    "sealed_decision": "decision_holdout",
}
RESERVATION_KEYS = (
    "effective_train_reservation",
    "prospective_evaluation_reservation",
    "replacement_training_reservation",
)
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
GIT_SHA = re.compile(r"[0-9a-f]{40}\Z")
LEGAL_NAME = re.compile(
    r"(?:^|[-_.])(license|licence|copying|notice|copyright|authors?)(?:[-_.]|$)",
    re.IGNORECASE,
)
BLOCKED_REPOSITORIES = {
    "python-trio/sniffio",
    "davidhalter/parso",
    "davidhalter/jedi",
    "gpxpy/gpxpy",
    "pypa/pyproject-hooks",
    "pypa/build",
}
BLOCKED_PROJECT_NAMES = {
    "sniffio",
    "parso",
    "jedi",
    "gpxpy",
    "pyproject-hooks",
    "build",
}
REQUIRED_FLOORS = {
    "minimum_train_families": 80,
    "minimum_validation_families": 20,
    "minimum_sealed_decision_families": 60,
    "minimum_independent_decision_groups": 8,
    "minimum_same_location_decision_cases": 30,
}


def _canonical_json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _repository(value):
    return reservations.repository_name(value)


def _relative_path(value):
    if not isinstance(value, str) or not value:
        raise ValueError("Evidence path must be a non-empty repository-relative path")
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Unsafe evidence path: {value!r}")
    return path


def _resolve(root, value):
    rel = _relative_path(value)
    path = root.joinpath(*rel.parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Evidence path escapes repository root: {value!r}")
    return path


def _read_ref(reference, root, read_bytes):
    if not isinstance(reference, dict):
        raise ValueError("Evidence reference must be an object with path and sha256")
    path_value = reference.get("path")
    expected = reference.get("sha256")
    if not isinstance(expected, str) or not SHA256.fullmatch(expected):
        raise ValueError(f"Evidence reference has invalid SHA-256: {path_value!r}")
    path = _resolve(root, path_value)
    try:
        data = read_bytes(path)
    except (OSError, KeyError) as error:
        raise ValueError(f"Missing evidence record: {path_value}") from error
    actual = _sha256(data)
    if actual != expected:
        raise ValueError(f"Evidence record changed: {path_value}")
    return data, actual, path


def _read_json_ref(reference, root, read_bytes, label):
    data, actual, path = _read_ref(reference, root, read_bytes)
    try:
        value = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} is not valid JSON: {reference.get('path')}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value, actual, path


def _verify_supersedes(document, document_path, root, read_bytes, *,
                       approval_sha256=None, required=False):
    supersedes = document.get("supersedes_for_effective_use")
    if supersedes is None:
        if required:
            raise ValueError("Reservation amendment must pin the exact prior reservation")
        return None
    if not isinstance(supersedes, dict):
        raise ValueError("Reservation supersedes record must include path and sha256")
    relative = _relative_path(supersedes.get("relative_path"))
    if len(relative.parts) == 1:
        previous_path = document_path.parent.joinpath(*relative.parts)
    else:
        previous_path = _resolve(root, relative.as_posix())
    expected = supersedes.get("sha256")
    if not isinstance(expected, str) or not SHA256.fullmatch(expected):
        raise ValueError("Prior reservation hash is invalid")
    try:
        previous_bytes = read_bytes(previous_path)
    except (OSError, KeyError) as error:
        raise ValueError("Prior reservation referenced by amendment is missing") from error
    if _sha256(previous_bytes) != expected:
        raise ValueError("Prior reservation hash changed")
    if approval_sha256 is not None and document.get("authorization_receipt_sha256") != approval_sha256:
        raise ValueError("Reservation amendment lacks the exact approval receipt pin")
    return expected


def _validate_authorization(receipt):
    if not isinstance(receipt, dict):
        raise ValueError("Explicit staged-acquisition approval receipt is required")
    if receipt.get("format") != "staged-source-acquisition-authorization-v1":
        raise ValueError("Unexpected staged-acquisition approval format")
    if receipt.get("authority") != "explicit_user_response_to_structured_approval":
        raise ValueError("Approval receipt lacks explicit user-response authority")
    if receipt.get("user_response") != {
        "authorize_staged_acquisition": True,
        "cpu_batch_capacity": "four_workers_two_hours",
    }:
        raise ValueError("Approval receipt does not contain the exact approved response")
    authorized = receipt.get("authorized_changes")
    expected_authorizations = {
        "separately_versioned_source_first_acquisition_guard": True,
        "evidence_backed_replacement_reservations": True,
        "isolated_validation_candidate_acquisition_after_source_checks": True,
        "isolated_sealed_decision_candidate_acquisition_after_source_checks": True,
    }
    if not isinstance(authorized, dict) or any(
        authorized.get(key) is not value for key, value in expected_authorizations.items()
    ):
        raise ValueError("Approval receipt does not authorize this staged source workflow")
    limits = receipt.get("resource_limits")
    if (
        not isinstance(limits, dict)
        or limits.get("maximum_cpu_workers") != 4
        or limits.get("maximum_seconds_per_worker") != 7200
        or not isinstance(limits.get("planned_roles"), list)
        or len(limits["planned_roles"]) != len(ROLE_SPLITS)
        or set(limits["planned_roles"]) != set(ROLE_SPLITS)
    ):
        raise ValueError("Approval receipt has missing or changed CPU/role limits")
    unchanged = receipt.get("unchanged_requirements")
    if not isinstance(unchanged, dict) or any(
        unchanged.get(key) != value for key, value in REQUIRED_FLOORS.items()
    ):
        raise ValueError("Approval receipt changed a required family or decision floor")
    required_unchanged = (
        "full_candidate_revision_and_third_party_licensing",
        "frozen_harness_image_policy_and_replay",
        "oracle_and_semantic_family_admission",
        "source_group_disjointness",
        "held_out_answers_isolated_from_training",
        "known_exclusions_and_quarantines_retained",
    )
    if any(unchanged.get(key) is not True for key in required_unchanged):
        raise ValueError("Approval receipt omits an unchanged downstream safeguard")
    for key in (
        "gpu_authorized",
        "model_training_authorized",
        "optimizer_probe_authorized",
        "serving_validation_authorized",
        "eligibility_granted_by_this_record",
        "sealing_granted_by_this_record",
    ):
        if receipt.get(key) is not False:
            raise ValueError(f"Approval receipt must keep {key}=false")


def _validate_reservations(record, root, read_bytes, approval_sha256):
    refs = record.get("reservation_snapshots")
    if not isinstance(refs, dict) or set(refs) != set(RESERVATION_KEYS):
        raise ValueError("All three pinned active reservation snapshots are required")

    documents = {}
    hashes = {}
    paths = {}
    for key in RESERVATION_KEYS:
        documents[key], hashes[key], paths[key] = _read_json_ref(
            refs[key], root, read_bytes, key
        )

    effective = documents["effective_train_reservation"]
    evaluation = documents["prospective_evaluation_reservation"]
    replacement = documents["replacement_training_reservation"]
    effective_ref_path = _relative_path(refs["effective_train_reservation"]["path"])
    superseded_hashes = {}
    superseded_hashes["effective_train_reservation"] = _verify_supersedes(
        effective, paths["effective_train_reservation"], root, read_bytes,
        approval_sha256=(
            approval_sha256
            if effective.get("format") != "e4b-effective-source-reservation-amendment-v4"
            else None
        ),
    )
    if (
        effective.get("format") == "e4b-effective-source-reservation-amendment-v4"
        and effective.get("supersedes_for_effective_use") is not None
        and effective.get("user_decision") != {
            "field": "public_training_sources",
            "value": "allow_provisional_training_sources_with_independent_holdouts",
        }
    ):
        raise ValueError("Active effective reservation amendment lacks its exact recorded approval")

    eval_doc = documents["prospective_evaluation_reservation"]
    eval_has_changes = bool(
        eval_doc.get("new_source_groups") or eval_doc.get("excluded_original_groups")
    )
    superseded_hashes["prospective_evaluation_reservation"] = _verify_supersedes(
        eval_doc, paths["prospective_evaluation_reservation"], root, read_bytes,
        approval_sha256=approval_sha256,
        required=eval_has_changes,
    )
    if eval_has_changes or eval_doc.get("supersedes_for_effective_use") is not None:
        declared_eval_path = eval_doc.get("effective_ledger_path")
        if isinstance(declared_eval_path, list):
            declared_eval_path = "/".join(declared_eval_path)
        if (
            _relative_path(declared_eval_path) != effective_ref_path
            or eval_doc.get("effective_ledger_sha256") != hashes["effective_train_reservation"]
        ):
            raise ValueError("Evaluation reservation amendment is stale against the effective ledger")

    superseded_hashes["replacement_training_reservation"] = _verify_supersedes(
        replacement, paths["replacement_training_reservation"], root, read_bytes,
        approval_sha256=approval_sha256,
        required=True,
    )
    declared_path = replacement.get("effective_ledger_path")
    if isinstance(declared_path, list):
        declared_path = "/".join(declared_path)
    if (
        _relative_path(declared_path) != effective_ref_path
        or replacement.get("effective_ledger_sha256") != hashes["effective_train_reservation"]
    ):
        raise ValueError("Replacement training reservation is stale against the effective ledger")
    if replacement.get("authorization_receipt_sha256") != approval_sha256:
        raise ValueError("Replacement reservation lacks the exact staged-approval receipt pin")

    evaluation_for_reconciliation = dict(evaluation)
    if evaluation_for_reconciliation.get("format") == (
        "prospective-replacement-source-reservation-v2"
    ):
        evaluation_for_reconciliation["format"] = (
            "prospective-replacement-source-reservation-v1"
        )
    training, evaluation_groups, excluded = reservations.reconcile_reservations(
        effective, evaluation_for_reconciliation, replacement
    )
    if excluded & training.keys():
        raise ValueError("Excluded source group appears in the training reservation")

    lineage_owners = {"qualified": {}, "simple": {}}

    def add_owner(source_group_id, canonical_repository, aliases):
        names = set(aliases) | {_repository(source_group_id), _repository(canonical_repository)}
        for name in names:
            lineage_owners["qualified"].setdefault(name, set()).add(
                _repository(source_group_id)
            )
            project = name.split("/")[-1]
            lineage_owners["simple"].setdefault(project, set()).add(
                _repository(source_group_id)
            )

    for row in effective.get("groups", []):
        add_owner(
            row["source_group_id"],
            row.get("canonical_repository", row["source_group_id"]),
            reservations.aliases(row),
        )
    for row in evaluation.get("new_source_groups", []):
        add_owner(
            row["source_group_id"],
            row.get("canonical_repository", row["source_group_id"]),
            reservations.aliases(row),
        )
    return {
        "training": training,
        "evaluation": evaluation_groups,
        "replacement_training_groups": {
            _repository(group_id) for group_id in replacement.get("source_groups", [])
        },
        "hashes": hashes,
        "superseded_hashes": superseded_hashes,
        "paths": paths,
        "lineage_owners": lineage_owners,
    }


def _validate_lineage(doc, source_group_id, canonical, aliases, lineage_owners):
    if (
        doc.get("format") != "staged-source-lineage-record-v1"
        or _repository(doc.get("source_group_id")) != source_group_id
        or _repository(doc.get("canonical_repository")) != canonical
    ):
        raise ValueError("Lineage record does not identify the reserved source group")
    source_aliases = doc.get("known_repository_aliases")
    if not isinstance(source_aliases, list) or {
        _repository(alias) for alias in source_aliases
    } != aliases:
        raise ValueError("Lineage record does not cover the complete reserved alias universe")
    scope = doc.get("scope")
    if (
        not isinstance(scope, dict)
        or scope.get("kind") != "finite"
        or not isinstance(scope.get("checked_metadata_sources"), list)
        or not scope["checked_metadata_sources"]
        or scope.get("known_alias_universe_complete") is not True
        or scope.get("global_negative_claim") is not False
    ):
        raise ValueError("Lineage must document a finite known-alias universe without global claims")
    if doc.get("unresolved_known_collisions") != []:
        raise ValueError("Known source-alias collision remains unresolved")
    related = doc.get("known_related_authored_lineages")
    unresolved_related = doc.get("unresolved_related_authored_lineages")
    if not isinstance(related, list) or not isinstance(unresolved_related, list):
        raise ValueError("Known and unresolved authored-lineage universes must be explicit")
    if unresolved_related:
        raise ValueError("Known related authored lineage remains unresolved")
    for name in related:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Related authored-lineage entries must be explicit identities")
        normalized = name.casefold()
        if "/" in normalized:
            normalized = _repository(normalized)
        elif not re.fullmatch(r"[a-z0-9_.-]+", normalized):
            raise ValueError(f"Invalid related authored-lineage identity: {name}")
        _check_not_excluded(normalized, set())
        if "/" in normalized:
            owners = lineage_owners["qualified"].get(normalized)
            if not owners:
                owners = lineage_owners["simple"].get(normalized.split("/")[-1])
        else:
            owners = lineage_owners["simple"].get(normalized)
        if not owners:
            raise ValueError(
                f"Known related authored lineage is outside the pinned reservation universe: {name}"
            )
        if len(owners) != 1:
            raise ValueError(f"Known related authored lineage has ambiguous reservation owners: {name}")
        owner = next(iter(owners))
        if owner != source_group_id:
            raise ValueError(
                f"Known related authored lineage belongs to another reserved source group: {name}"
            )


def _validate_revision(doc, source_group_id, canonical, pinned_revision):
    if (
        doc.get("format") != "staged-source-revision-record-v1"
        or _repository(doc.get("source_group_id")) != source_group_id
        or _repository(doc.get("canonical_repository")) != canonical
        or doc.get("resolved_git_revision") != pinned_revision
        or doc.get("resolution_method") != "pinned_git_commit"
        or not isinstance(doc.get("tree_sha"), str)
        or not GIT_SHA.fullmatch(doc["tree_sha"])
    ):
        raise ValueError("Source revision is not resolved to the pinned Git commit")
    return doc["tree_sha"]


def _validate_license_inventory(doc, source_group_id, pinned_revision, source_root,
                                pinned_tree_sha, root, read_bytes):
    if (
        doc.get("format") != "staged-source-license-inventory-v1"
        or _repository(doc.get("source_group_id")) != source_group_id
        or doc.get("pinned_revision") != pinned_revision
        or doc.get("tree_sha") != pinned_tree_sha
    ):
        raise ValueError("Source-root license inventory is not pinned to this source")
    tree = doc.get("tracked_paths")
    files = doc.get("legal_files")
    if not isinstance(tree, list) or not tree or not isinstance(files, list) or not files:
        raise ValueError("Source-root tracked tree and legal-file inventory are required")
    normalized_tree = [_relative_path(path).as_posix() for path in tree]
    if len(set(normalized_tree)) != len(normalized_tree):
        raise ValueError("Source tree manifest contains duplicate paths")
    legal_paths = {
        path for path in normalized_tree
        if LEGAL_NAME.search(PurePosixPath(path).name)
    }
    declared = {}
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Legal file inventory entries must include path and sha256")
        path = _relative_path(item.get("path")).as_posix()
        digest = item.get("sha256")
        if path in declared or not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise ValueError(f"Invalid or duplicate legal-file inventory entry: {path}")
        declared[path] = digest
    if not legal_paths or set(declared) != legal_paths:
        raise ValueError("Legal-file inventory does not exactly cover tracked root notices")
    for relative, expected in declared.items():
        actual_path = _resolve(root, (PurePosixPath(source_root) / relative).as_posix())
        try:
            content = read_bytes(actual_path)
        except (OSError, KeyError) as error:
            raise ValueError(f"Missing source-root legal file: {relative}") from error
        if not content or _sha256(content) != expected:
            raise ValueError(f"Source-root legal file is empty or changed: {relative}")
    return sorted(legal_paths)


def _validate_benchmark(doc, source_group_id, aliases):
    if (
        doc.get("format") != "revision_pinned_exact_repository_metadata_v1"
        or doc.get("dataset") != BENCHMARK_DATASET
        or doc.get("config") != BENCHMARK_CONFIG
        or doc.get("split") != BENCHMARK_SPLIT
    ):
        raise ValueError("Unexpected benchmark metadata format")
    dataset_revision = doc.get("revision")
    if dataset_revision != BENCHMARK_REVISION:
        raise ValueError("Benchmark metadata is not pinned to the authorized SWE-rebench revision")
    resolution = doc.get("revision_resolution")
    if (
        not isinstance(resolution, dict)
        or resolution.get("response_revision") != dataset_revision
        or not isinstance(resolution.get("response_sha256"), str)
        or not SHA256.fullmatch(resolution["response_sha256"])
    ):
        raise ValueError("Benchmark revision resolver does not match the pinned query revision")
    scope = doc.get("scope")
    if (
        not isinstance(scope, dict)
        or scope.get("kind") != "finite"
        or scope.get("target") != "canonical_and_recorded_aliases_only"
        or scope.get("global_negative_claim") is not False
    ):
        raise ValueError("Benchmark clearance must declare its finite known-alias scope")
    results = doc.get("results")
    if not isinstance(results, list):
        raise ValueError("Pinned benchmark metadata has no query result rows")
    by_alias = {}
    for row in results:
        if not isinstance(row, dict):
            raise ValueError("Benchmark result rows must be objects")
        name = _repository(row.get("repository"))
        if name in by_alias:
            raise ValueError(f"Duplicate benchmark metadata row: {name}")
        by_alias[name] = row
    for alias in aliases:
        row = by_alias.get(alias)
        if row is None:
            raise ValueError(f"Benchmark metadata omits known alias: {alias}")
        if (
            row.get("length") != 0
            or row.get("returned_rows") != 0
            or row.get("matching_rows") != 0
            or row.get("partial") is not False
            or row.get("response_revision") != dataset_revision
            or row.get("exact_name_benchmark_member") is not False
        ):
            raise ValueError(f"Benchmark metadata is not clear and pinned for alias: {alias}")
    positive = {
        _repository(name)
        for name in doc.get("benchmark_positive_repositories", [])
    }
    if positive & aliases:
        raise ValueError("Known source alias is benchmark-positive in the pinned metadata")
    return dataset_revision


def _validate_prior_exposure(doc, source_group_id, root, read_bytes):
    if (
        doc.get("format") != "staged-finite-prior-exposure-record-v1"
        or _repository(doc.get("source_group_id")) != source_group_id
    ):
        raise ValueError("Prior-exposure record does not identify this source group")
    scope = doc.get("scope")
    if (
        not isinstance(scope, dict)
        or scope.get("kind") != "finite"
        or not isinstance(scope.get("scope_id"), str)
        or not scope["scope_id"].strip()
        or not isinstance(scope.get("checked_artifact_classes"), list)
        or not scope["checked_artifact_classes"]
        or scope.get("global_negative_claim") is not False
        or type(scope.get("checked_artifact_count")) is not int
        or scope["checked_artifact_count"] < 1
    ):
        raise ValueError("Prior-exposure scope must be finite and documented")
    if doc.get("outcome") != "no_known_answer_exposure_in_scope" or doc.get("findings") != []:
        raise ValueError("Prior-exposure record reports exposure or lacks a bounded clean result")
    support = doc.get("supporting_records")
    if not isinstance(support, list) or not support:
        raise ValueError("Prior-exposure result needs hashed supporting records")
    total_checked = 0
    for reference in support:
        item, _, _ = _read_json_ref(reference, root, read_bytes, "prior-exposure support")
        if (
            item.get("format") != "staged-prior-exposure-support-v1"
            or _repository(item.get("source_group_id")) != source_group_id
            or item.get("scope_id") != scope["scope_id"]
            or type(item.get("artifacts_checked")) is not int
            or item["artifacts_checked"] < 1
            or item.get("known_answer_matches") != 0
            or item.get("answer_content_accessed") is not False
        ):
            raise ValueError("Prior-exposure support does not substantiate the finite no-answer result")
        total_checked += item["artifacts_checked"]
    if total_checked < scope["checked_artifact_count"]:
        raise ValueError("Prior-exposure support does not cover the documented finite scope")


def _check_not_excluded(group_id, aliases):
    identities = set(aliases) | {group_id}
    for identity in identities:
        if identity in BLOCKED_REPOSITORIES:
            raise ValueError(f"Known quarantined or excluded source: {identity}")
        project = identity.split("/")[-1]
        if project in BLOCKED_PROJECT_NAMES:
            raise ValueError(f"Known quarantined or excluded source alias: {identity}")


def authorize_staged_acquisition(evidence, authorization_receipt, *,
                                 authorization_sha256=None, authorization_bytes=None, root=ROOT,
                                 read_bytes=None):
    """Validate finite source evidence and issue a role-bound, non-eligibility certificate."""
    root = Path(root)
    if read_bytes is None:
        read_bytes = lambda path: path.read_bytes()
    _validate_authorization(authorization_receipt)
    approval_data = authorization_bytes or _canonical_json_bytes(authorization_receipt)
    if authorization_bytes is not None:
        try:
            decoded_approval = json.loads(authorization_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Approval receipt bytes are not valid JSON") from error
        if decoded_approval != authorization_receipt:
            raise ValueError("Approval receipt bytes differ from the validated receipt")
    approval_sha = _sha256(approval_data)
    if authorization_sha256 is not None and authorization_sha256 != approval_sha:
        raise ValueError("Approval receipt hash changed")
    if not SHA256.fullmatch(approval_sha):
        raise ValueError("Approval receipt SHA-256 is invalid")
    if not isinstance(evidence, dict) or evidence.get("format") != FORMAT:
        raise ValueError("Unexpected staged source-evidence format")
    for key in ("eligible", "sealed", "admitted", "training_ready"):
        if key in evidence and evidence[key] is not False:
            raise ValueError(f"Source evidence cannot grant {key}")

    role = evidence.get("acquisition_role")
    if role not in ROLE_SPLITS:
        raise ValueError(f"Unsupported role-bound acquisition lane: {role!r}")
    source_group = _repository(evidence.get("source_group_id"))
    expected_split = ROLE_SPLITS[role]
    pinned_revision = evidence.get("pinned_revision")
    if not isinstance(pinned_revision, str) or not GIT_SHA.fullmatch(pinned_revision):
        raise ValueError("Source group must be pinned to a full Git commit SHA")
    source_root = evidence.get("source_root")
    _relative_path(source_root)

    ledger = _validate_reservations(evidence, root, read_bytes, approval_sha)
    if role.startswith("training_data_"):
        group = ledger["training"].get(source_group)
        if group is None or source_group not in ledger["replacement_training_groups"]:
            raise ValueError("Training source is not in the explicitly reserved training lane")
        split = "train_development"
    else:
        group = ledger["evaluation"].get(source_group)
        if group is None:
            raise ValueError("Evaluation source is not in an explicit validation/decision reservation")
        split = group["reserved_split"]
    if split != expected_split:
        raise ValueError(f"Role {role} cannot acquire from reserved split {split}")

    aliases = set(group["aliases"])
    _check_not_excluded(source_group, aliases)
    canonical = _repository(group.get("canonical_repository", group["source_group_id"]))
    if canonical not in aliases:
        raise ValueError("Canonical repository is missing from the reserved alias universe")

    lineage, lineage_sha, _ = _read_json_ref(
        evidence.get("lineage_record"), root, read_bytes, "lineage record"
    )
    _validate_lineage(
        lineage, source_group, canonical, aliases, ledger["lineage_owners"]
    )
    revision, revision_sha, _ = _read_json_ref(
        evidence.get("revision_record"), root, read_bytes, "revision record"
    )
    tree_sha = _validate_revision(revision, source_group, canonical, pinned_revision)
    license_doc, license_sha, _ = _read_json_ref(
        evidence.get("license_inventory_record"), root, read_bytes, "source-root license inventory"
    )
    legal_files = _validate_license_inventory(
        license_doc, source_group, pinned_revision, source_root, tree_sha, root, read_bytes
    )
    benchmark, benchmark_sha, _ = _read_json_ref(
        evidence.get("benchmark_metadata_record"), root, read_bytes, "benchmark metadata"
    )
    benchmark_revision = _validate_benchmark(benchmark, source_group, aliases)
    prior, prior_sha, _ = _read_json_ref(
        evidence.get("prior_exposure_record"), root, read_bytes, "prior-exposure record"
    )
    _validate_prior_exposure(prior, source_group, root, read_bytes)

    return {
        "format": CERTIFICATE_FORMAT,
        "status": "source_checks_passed_candidate_acquisition_authorized",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_group_id": group["source_group_id"],
        "canonical_repository": canonical,
        "approval_receipt_sha256": approval_sha,
        "known_repository_aliases": sorted(aliases),
        "reserved_split": split,
        "acquisition_role": role,
        "isolated_cpu_candidate_acquisition_authorized": True,
        "acquisition_performed": False,
        "source_check_receipts": {
            "lineage": {
                "passed": True,
                "scope": lineage["scope"],
                "known_related_authored_lineages":
                    lineage["known_related_authored_lineages"],
                "sha256": lineage_sha,
            },
            "pinned_git_revision": {
                "passed": True,
                "revision": pinned_revision,
                "sha256": revision_sha,
            },
            "source_root_legal_files": {
                "passed": True,
                "paths": legal_files,
                "inventory_sha256": license_sha,
                "candidate_license_qualification": "pending",
            },
            "pinned_benchmark_aliases": {
                "passed": True,
                "scope": benchmark["scope"],
                "dataset": BENCHMARK_DATASET,
                "config": BENCHMARK_CONFIG,
                "split": BENCHMARK_SPLIT,
                "dataset_revision": benchmark_revision,
                "aliases_checked": sorted(aliases),
                "sha256": benchmark_sha,
            },
            "finite_prior_exposure": {
                "passed": True,
                "scope": prior["scope"],
                "scope_id": prior["scope"]["scope_id"],
                "sha256": prior_sha,
            },
            "reservation_snapshots": ledger["hashes"],
            "reservation_supersedes_sha256": ledger["superseded_hashes"],
        },
        "resource_limits": {
            "capacity": "four_workers_two_hours",
            "maximum_cpu_workers_across_roles": 4,
            "maximum_seconds_per_worker": 7200,
            "gpu_authorized": False,
            "model_training_authorized": False,
            "optimizer_probe_authorized": False,
            "serving_validation_authorized": False,
        },
        "unchanged_admission_floors": REQUIRED_FLOORS.copy(),
        "candidate_qualification_pending": [
            "candidate revision and third-party licensing",
            "frozen harness/image/policy replay and oracle sufficiency",
            "candidate deduplication, semantic distinctness, and source isolation",
            "family admission and split-level minimum floors",
        ],
        "eligible": False,
        "sealed": False,
        "admitted": False,
        "training_ready": False,
        "source_eligibility_granted": False,
        "sealed_answers_read": False,
        "heldout_answers_acquired": False,
        "limitations": [
            "Source checks are bounded to the recorded aliases, repository metadata, pinned benchmark universe, source-root legal files, and finite exposure scope.",
            "A source-stage pass is not candidate revision-license qualification, replay/oracle admission, semantic deduplication, eligibility, or sealing.",
            "No candidate material or held-out answer was acquired by this guard.",
        ],
    }


def _load_json(path):
    data = path.read_bytes()
    try:
        value = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid JSON file: {path}") from error
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value, data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True,
                        help="Role-bound source-evidence JSON, relative to repository root")
    parser.add_argument("--authorization-receipt", type=Path, default=APPROVAL_PATH,
                        help="Explicit user approval receipt; defaults to the persisted receipt")
    parser.add_argument("--out", type=Path, required=True,
                        help="New certificate path under repository Outputs")
    args = parser.parse_args(argv)
    evidence_path = args.evidence.resolve()
    approval_path = args.authorization_receipt.resolve()
    output = args.out.resolve()
    if not evidence_path.is_relative_to(ROOT) or not approval_path.is_relative_to(ROOT):
        raise ValueError("Evidence and approval receipt must be inside the repository")
    if not output.is_relative_to(ROOT / "Outputs"):
        raise ValueError("Certificate output must be under repository Outputs")
    if output.exists():
        raise FileExistsError(output)

    evidence, evidence_bytes = _load_json(evidence_path)
    approval, approval_bytes = _load_json(approval_path)
    report = authorize_staged_acquisition(
        evidence,
        approval,
        authorization_bytes=approval_bytes,
        read_bytes=lambda path: path.read_bytes(),
    )
    report["input_sha256"] = {
        "source_evidence": _sha256(evidence_bytes),
        "authorization_receipt": _sha256(approval_bytes),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(json.dumps({
        "certificate": str(output),
        "status": report["status"],
        "acquisition_role": report["acquisition_role"],
        "source_group_id": report["source_group_id"],
        "isolated_cpu_candidate_acquisition_authorized":
            report["isolated_cpu_candidate_acquisition_authorized"],
        "eligible": report["eligible"],
        "sealed": report["sealed"],
        "training_ready": report["training_ready"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
