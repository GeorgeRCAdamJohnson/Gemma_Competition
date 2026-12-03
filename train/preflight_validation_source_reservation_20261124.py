"""Fail-closed preflight for validation source-group acquisition."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
TRAIN_RESERVATION = (
    ROOT / "Outputs" / "independent-discovery-reservation-20261121-v1"
    / "effective-reservation-amendment-v4.json"
)
EVALUATION_RESERVATION = (
    ROOT / "Outputs" / "replacement-source-prospective-reservation-20261123-v1"
    / "reservation.json"
)
TRAINING_REPLACEMENT_RESERVATION = (
    ROOT / "Outputs" / "replacement-training-source-prospective-reservation-20261124-v1"
    / "reservation.json"
)
EVALUATION_METADATA = (
    ROOT / "Outputs" / "evaluation-repository-revision-metadata-20261124-v1"
    / "assessment.json"
)
QUALIFICATION_REGISTER = (
    ROOT / "Outputs" / "validation-source-full-gate-qualification-v1"
    / "assessment.json"
)
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
EVALUATION_SPLITS = {"validation", "decision_holdout"}
QUALIFICATION_FORMAT = "full-validation-source-qualification-v1"
REQUIRED_GATES = (
    "source_lineage",
    "revision_license",
    "benchmark_clearance",
    "prior_exposure",
    "semantic_distinctness",
)


def repository_name(value):
    if not isinstance(value, str) or not REPOSITORY.fullmatch(value):
        raise ValueError(f"Invalid source-group identity: {value!r}")
    return value.casefold()


def index_groups(groups):
    indexed = {}
    for group in groups:
        key = repository_name(group["source_group_id"])
        if key in indexed:
            raise ValueError(f"Duplicate source group: {key}")
        indexed[key] = group
    return indexed


def aliases(group):
    names = group.get("known_repository_aliases")
    if not isinstance(names, list) or not names:
        raise ValueError(f"Missing known aliases for {group['source_group_id']}")
    result = {repository_name(name) for name in names}
    if repository_name(group["source_group_id"]) not in result:
        raise ValueError(f"Source group missing from aliases: {group['source_group_id']}")
    canonical = group.get("canonical_repository")
    if canonical is not None and repository_name(canonical) not in result:
        raise ValueError(f"Canonical repository missing from aliases: {canonical}")
    return result


def reconcile_reservations(train_reservation, evaluation_reservation, training_replacement):
    if train_reservation.get("format") != "e4b-effective-source-reservation-amendment-v4":
        raise ValueError("Unexpected effective source reservation format")
    if evaluation_reservation.get("format") != "prospective-replacement-source-reservation-v1":
        raise ValueError("Unexpected prospective evaluation reservation format")

    original = index_groups(train_reservation.get("groups", []))
    quarantine = {
        repository_name(group_id)
        for group_id in train_reservation.get("quarantined_group_ids", [])
    }
    if not quarantine <= original.keys():
        raise ValueError("Quarantined group missing from the effective source reservation")

    training = {}
    original_evaluation = {}
    excluded = set(quarantine)
    for key, group in original.items():
        split = group.get("effective_provisional_split")
        status = group.get("status")
        if key in quarantine:
            if status != "quarantined":
                raise ValueError(f"Quarantine ledger conflicts for {key}")
            continue
        if status == "quarantined":
            raise ValueError(f"Quarantined group missing from quarantine list: {key}")
        if split == "train_development":
            training[key] = {
                "source_group_id": group["source_group_id"],
                "canonical_repository": group.get("canonical_repository", group["source_group_id"]),
                "reserved_split": split,
                "aliases": aliases(group),
            }
        elif split in EVALUATION_SPLITS:
            original_evaluation[key] = {
                "source_group_id": group["source_group_id"],
                "canonical_repository": group.get("canonical_repository", group["source_group_id"]),
                "reserved_split": split,
                "aliases": aliases(group),
            }
        else:
            raise ValueError(f"Unrecognized effective reservation split for {key}: {split!r}")

    if not training:
        raise ValueError("No train-development groups in effective reservation")

    replacement_train_groups = training_replacement.get("source_groups")
    if not isinstance(replacement_train_groups, list) or not replacement_train_groups:
        raise ValueError("Replacement training reservation has no source groups")
    if not {
        repository_name(group_id) for group_id in replacement_train_groups
    } <= training.keys():
        raise ValueError("Replacement training group is not reserved for train development")

    excluded_original = {
        repository_name(group_id)
        for group_id in evaluation_reservation.get("excluded_original_groups", [])
    }
    if not excluded_original <= original_evaluation.keys():
        raise ValueError("Excluded original group is not an original validation/decision reservation")
    excluded.update(excluded_original)

    remaining = {}
    for row in evaluation_reservation.get("remaining_original_reservations", []):
        key = repository_name(row["source_group_id"])
        group = original_evaluation.get(key)
        if group is None or group["reserved_split"] != row.get("reserved_split"):
            raise ValueError(f"Remaining original reservation conflicts with ledger: {key}")
        if key in remaining or key in excluded:
            raise ValueError(f"Duplicate or excluded original reservation: {key}")
        remaining[key] = group
    if set(remaining) | excluded_original != set(original_evaluation):
        raise ValueError("Original evaluation reservations are not fully reconciled")

    evaluation = dict(remaining)
    for row in evaluation_reservation.get("new_source_groups", []):
        key = repository_name(row["source_group_id"])
        split = row.get("reserved_split")
        if key in original or key in evaluation or key in excluded:
            raise ValueError(f"New evaluation source is already reserved or excluded: {key}")
        if split not in EVALUATION_SPLITS:
            raise ValueError(f"Unexpected replacement evaluation split for {key}: {split!r}")
        group = {
            "source_group_id": row["source_group_id"],
            "canonical_repository": row.get("canonical_repository"),
            "reserved_split": split,
            "aliases": aliases(row),
        }
        if repository_name(group["canonical_repository"]) != key:
            raise ValueError(f"Replacement canonical repository differs from group: {key}")
        evaluation[key] = group

    expected_counts = {"validation": 4, "decision_holdout": 8}
    actual_counts = {
        split: sum(group["reserved_split"] == split for group in evaluation.values())
        for split in ("validation", "decision_holdout")
    }
    if actual_counts != expected_counts:
        raise ValueError(f"Unexpected merged evaluation reservation counts: {actual_counts}")

    owners = {}
    for groups in (training, original_evaluation, evaluation):
        for key, group in groups.items():
            for alias in group["aliases"]:
                owner = owners.get(alias)
                if owner is not None and owner != key:
                    raise ValueError(f"Known source alias collision: {alias}")
                owners[alias] = key
    for key in quarantine:
        group = original[key]
        for alias in aliases(group):
            owner = owners.get(alias)
            if owner is not None and owner != key:
                raise ValueError(f"Quarantined source alias collides with reserved group: {alias}")
            owners[alias] = key

    return training, evaluation, excluded


def index_evaluation_metadata(metadata, evaluation):
    if metadata.get("status") != "metadata_only_not_eligible_not_sealed":
        raise ValueError("Unexpected repository metadata status")
    by_repository = {}
    for row in metadata.get("repositories", []):
        key = repository_name(row["requested"])
        if key in by_repository:
            raise ValueError(f"Duplicate evaluation metadata repository: {key}")
        by_repository[key] = row

    expected = {
        repository_name(group["canonical_repository"]): (key, group)
        for key, group in evaluation.items()
    }
    if by_repository.keys() != expected.keys():
        raise ValueError("Evaluation metadata does not cover exactly the merged reservations")

    indexed = {}
    for canonical, (key, group) in expected.items():
        row = by_repository[canonical]
        expected_split = "decision" if group["reserved_split"] == "decision_holdout" else "validation"
        if row.get("prospective_split") != expected_split:
            raise ValueError(f"Metadata split conflicts with reservation: {canonical}")
        if type(row.get("eligible")) is not bool or type(row.get("sealed")) is not bool:
            raise ValueError(f"Eligibility/seal status is missing for {canonical}")
        indexed[key] = row
    return indexed


def valid_qualification(group, record):
    if not isinstance(record, dict):
        return False
    if (
        record.get("format") != QUALIFICATION_FORMAT
        or record.get("status") != "qualified_source_group"
        or record.get("eligible") is not True
        or record.get("source_group_id") != group["source_group_id"]
        or record.get("metadata_only") is not False
    ):
        return False
    evidence = record.get("gate_evidence")
    if not isinstance(evidence, dict):
        return False
    for gate in REQUIRED_GATES:
        item = evidence.get(gate)
        if (
            not isinstance(item, dict)
            or item.get("passed") is not True
            or not isinstance(item.get("receipt_sha256"), str)
            or not SHA256.fullmatch(item["receipt_sha256"])
        ):
            return False
    return True


def preflight(train_reservation, evaluation_reservation, training_replacement,
              evaluation_metadata, requested_groups, qualification_records=None):
    if not requested_groups:
        raise ValueError("At least one validation source group is required")
    requested_keys = [repository_name(group_id) for group_id in requested_groups]
    if len(set(requested_keys)) != len(requested_keys):
        raise ValueError("Duplicate requested source group")

    training, evaluation, excluded = reconcile_reservations(
        train_reservation, evaluation_reservation, training_replacement
    )
    eligibility = index_evaluation_metadata(evaluation_metadata, evaluation)
    qualification_records = qualification_records or {}
    reservations = {}
    for groups, disposition in ((training, "train"), (evaluation, "evaluation")):
        for key, group in groups.items():
            for alias in group["aliases"]:
                reservations[alias] = (key, group, disposition)
    for key in excluded:
        group = train_reservation["groups"][next(
            i for i, row in enumerate(train_reservation["groups"])
            if repository_name(row["source_group_id"]) == key
        )]
        group_aliases = aliases(group)
        for alias in group_aliases:
            reservations[alias] = (key, {
                "source_group_id": group["source_group_id"],
                "canonical_repository": group.get("canonical_repository", group["source_group_id"]),
                "reserved_split": group.get("effective_provisional_split"),
                "aliases": group_aliases,
            }, "excluded")

    results = []
    for requested, key in zip(requested_groups, requested_keys):
        reserved = reservations.get(key)
        if reserved is None:
            results.append({
                "requested_group": requested,
                "resolved_source_group": None,
                "reserved_split": None,
                "preflight_passed": False,
                "reason": "unknown_group",
            })
            continue
        resolved_key, group, disposition = reserved
        split = group.get("reserved_split")
        if disposition == "excluded":
            reason = "excluded_group"
        elif disposition == "train":
            reason = "train_development_group"
        elif split == "decision_holdout":
            reason = "decision_holdout_group"
        elif split != "validation":
            reason = "not_validation_reserved"
        else:
            metadata_row = eligibility[resolved_key]
            if metadata_row["eligible"] is False:
                reason = "eligible_false"
            elif metadata_row["sealed"] is not False:
                reason = "sealed_or_unsealed_status_invalid"
            elif metadata_row["eligible"] is not True:
                reason = "eligibility_unknown"
            else:
                qualification = qualification_records.get(resolved_key)
                if not valid_qualification(group, qualification):
                    reason = "full_gate_qualification_receipt_required"
                else:
                    reason = None
        results.append({
            "requested_group": requested,
            "resolved_source_group": group["source_group_id"],
            "reserved_split": split,
            "preflight_passed": reason is None,
            "reason": reason or "validation_acquisition_preflight_passed",
        })

    return {
        "format": "validation_source_acquisition_preflight_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": (
            "passed_for_source_acquisition"
            if all(row["preflight_passed"] for row in results)
            else "blocked"
        ),
        "counts": {
            "requested_groups": len(results),
            "preflight_passed": sum(row["preflight_passed"] for row in results),
            "blocked": sum(not row["preflight_passed"] for row in results),
        },
        "results": results,
        "source_eligibility_granted_by_preflight": False,
        "sealed_answers_read": False,
        "training_ready": False,
        "limitations": [
            "This tool reconciles source-group reservations and checks an existing full-gate qualification receipt; it never creates eligibility.",
            "Repository metadata marked eligible=true is insufficient without separate source-lineage, revision-license, benchmark, prior-exposure, and semantic-distinctness receipts.",
            "A passed preflight authorizes only validation-source acquisition, not candidate admission, family qualification, or model training.",
            "No issue, fix, test, patch, label, benchmark row, or sealed answer is loaded by this tool.",
        ],
    }


def load_json(path):
    data = path.read_bytes()
    return json.loads(data), data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", action="append", required=True,
                        help="Reserved validation source-group identity; may be repeated")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.out.resolve()
    if not output.is_relative_to(ROOT / "Outputs"):
        raise ValueError("Output must be under repository Outputs")
    if output.exists():
        raise FileExistsError(output)

    paths = {
        "effective_train_reservation": TRAIN_RESERVATION,
        "prospective_evaluation_reservation": EVALUATION_RESERVATION,
        "replacement_train_reservation": TRAINING_REPLACEMENT_RESERVATION,
        "evaluation_repository_metadata": EVALUATION_METADATA,
    }
    decoded = {}
    input_bytes = {}
    for name, path in paths.items():
        decoded[name], input_bytes[name] = load_json(path)
    qualification_records = {}
    if QUALIFICATION_REGISTER.exists():
        register, register_bytes = load_json(QUALIFICATION_REGISTER)
        if register.get("format") != "validation_source_qualification_register_v1":
            raise ValueError("Unexpected full-gate qualification register format")
        for row in register.get("records", []):
            key = repository_name(row["source_group_id"])
            if key in qualification_records:
                raise ValueError(f"Duplicate qualification record: {key}")
            qualification_records[key] = row
        input_bytes["full_gate_qualification_register"] = register_bytes

    report = preflight(
        decoded["effective_train_reservation"],
        decoded["prospective_evaluation_reservation"],
        decoded["replacement_train_reservation"],
        decoded["evaluation_repository_metadata"],
        args.group,
        qualification_records,
    )
    report["input_sha256"] = {
        name: hashlib.sha256(data).hexdigest() for name, data in input_bytes.items()
    }
    report["auditor_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(json.dumps({
        "assessment": str(output),
        "status": report["status"],
        "counts": report["counts"],
        "source_eligibility_granted_by_preflight": False,
        "training_ready": False,
    }, indent=2))
    return int(report["status"] != "passed_for_source_acquisition")


if __name__ == "__main__":
    raise SystemExit(main())
