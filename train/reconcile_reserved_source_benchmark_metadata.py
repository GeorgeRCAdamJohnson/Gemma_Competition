"""Reconcile reserved source-group aliases with a pinned, count-only benchmark screen."""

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
BENCHMARK_ASSESSMENT = (
    ROOT / "Outputs" / "source-reservation-benchmark-metadata-20261124-v1"
    / "assessment.json"
)
DATASET = "nebius/SWE-rebench"
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
REVISION = re.compile(r"[0-9a-f]{40}\Z")
EVALUATION_SPLITS = {"validation", "decision_holdout"}
EXPECTED_EVALUATION_COUNTS = {"validation": 4, "decision_holdout": 8}


def repository_name(value):
    if not isinstance(value, str) or not REPOSITORY.fullmatch(value):
        raise ValueError(f"Invalid repository name: {value!r}")
    return value.casefold()


def index_groups(groups):
    indexed = {}
    for group in groups:
        key = repository_name(group["source_group_id"])
        if key in indexed:
            raise ValueError(f"Duplicate reserved source group: {key}")
        indexed[key] = group
    return indexed


def group_aliases(group):
    names = group.get("known_repository_aliases")
    if not isinstance(names, list) or not names:
        raise ValueError(f"Missing known aliases for {group['source_group_id']}")
    aliases = {repository_name(name) for name in names}
    if repository_name(group["source_group_id"]) not in aliases:
        raise ValueError(f"Source group missing from aliases: {group['source_group_id']}")
    return aliases


def reserved_groups(train_reservation, evaluation_reservation):
    if train_reservation.get("format") != "e4b-effective-source-reservation-amendment-v4":
        raise ValueError("Unexpected effective training reservation format")
    if evaluation_reservation.get("format") != "prospective-replacement-source-reservation-v1":
        raise ValueError("Unexpected prospective evaluation reservation format")

    train_index = index_groups(train_reservation.get("groups", []))
    training = {}
    for key, group in train_index.items():
        if group.get("effective_provisional_split") == "train_development":
            if group.get("status") == "quarantined":
                raise ValueError(f"Quarantined source is reserved for training: {key}")
            training[key] = {
                "source_group_id": group["source_group_id"],
                "reserved_split": "train_development",
                "aliases": group_aliases(group),
            }
    if not training:
        raise ValueError("No train-development source groups are reserved")

    excluded = {
        repository_name(name)
        for name in evaluation_reservation.get("excluded_original_groups", [])
    }
    if not excluded <= train_index.keys():
        raise ValueError("Excluded evaluation source missing from effective reservation")

    evaluation = {}
    for group in evaluation_reservation.get("new_source_groups", []):
        key = repository_name(group["source_group_id"])
        if key in train_index or key in evaluation:
            raise ValueError(f"New evaluation source is already reserved: {key}")
        if repository_name(group.get("canonical_repository")) != key:
            raise ValueError(f"Evaluation canonical repository differs from group: {key}")
        split = group.get("reserved_split")
        if split not in EVALUATION_SPLITS:
            raise ValueError(f"Unexpected evaluation split for {key}: {split!r}")
        evaluation[key] = {
            "source_group_id": group["source_group_id"],
            "reserved_split": split,
            "aliases": group_aliases(group),
        }

    for group in evaluation_reservation.get("remaining_original_reservations", []):
        key = repository_name(group["source_group_id"])
        original = train_index.get(key)
        split = group.get("reserved_split")
        if (
            original is None
            or original.get("status") == "quarantined"
            or original.get("effective_provisional_split") != split
        ):
            raise ValueError(f"Original evaluation reservation conflicts with ledger: {key}")
        if key in excluded or key in evaluation:
            raise ValueError(f"Excluded or duplicate evaluation source: {key}")
        if split not in EVALUATION_SPLITS:
            raise ValueError(f"Unexpected evaluation split for {key}: {split!r}")
        evaluation[key] = {
            "source_group_id": original["source_group_id"],
            "reserved_split": split,
            "aliases": group_aliases(original),
        }

    counts = {
        split: sum(group["reserved_split"] == split for group in evaluation.values())
        for split in sorted(EVALUATION_SPLITS)
    }
    if counts != EXPECTED_EVALUATION_COUNTS:
        raise ValueError(f"Unexpected prospective evaluation reservation counts: {counts}")

    alias_owners = {}
    for group_set in (training, evaluation):
        for key, group in group_set.items():
            for alias in group["aliases"]:
                owner = alias_owners.get(alias)
                if owner is not None and owner != key:
                    raise ValueError(
                        f"Known alias collision: {alias} belongs to {owner} and {key}"
                    )
                alias_owners[alias] = key

    return training, evaluation


def reconcile(train_reservation, evaluation_reservation, benchmark):
    training, evaluation = reserved_groups(train_reservation, evaluation_reservation)
    if benchmark.get("format") != "revision_pinned_exact_repository_metadata_v1":
        raise ValueError("Unexpected benchmark metadata format")
    if benchmark.get("dataset") != DATASET or not REVISION.fullmatch(
        benchmark.get("revision", "")
    ):
        raise ValueError("Benchmark dataset or revision is invalid")

    expected_aliases = {}
    for split, groups in (
        ("train_development", training),
        ("evaluation", evaluation),
    ):
        for key, group in groups.items():
            for alias in group["aliases"]:
                expected_aliases[alias] = (key, split, group["reserved_split"])

    results = {}
    for row in benchmark.get("results", []):
        repository = row.get("repository")
        key = repository_name(repository)
        if key in results:
            raise ValueError(f"Duplicate benchmark repository result: {repository}")
        if key not in expected_aliases:
            raise ValueError(f"Unexpected benchmark repository result: {repository}")
        count = row.get("matching_rows")
        if type(count) is not int or count < 0:
            raise ValueError(f"Invalid benchmark match count for {repository}")
        if (
            row.get("returned_rows") != 0
            or row.get("length") != 0
            or row.get("partial") is not False
            or row.get("response_revision") != benchmark["revision"]
            or row.get("exact_name_benchmark_member") is not (count > 0)
        ):
            raise ValueError(f"Benchmark result is not pinned and count-only: {repository}")
        results[key] = row

    if results.keys() != expected_aliases.keys():
        missing = sorted(expected_aliases.keys() - results.keys())
        raise ValueError(f"Benchmark screen omitted reserved aliases: {missing}")
    positives = sorted(
        row["repository"] for row in results.values()
        if row["exact_name_benchmark_member"]
    )
    if benchmark.get("benchmark_positive_repositories") != positives:
        raise ValueError("Benchmark positive repository list does not match result counts")
    if (
        benchmark.get("source_eligibility_established") is not False
        or benchmark.get("all_benchmark_clearance") is not False
        or benchmark.get("training_ready") is not False
    ):
        raise ValueError("Benchmark receipt overstates eligibility or readiness")

    training_hits = sorted(
        row["repository"]
        for key, row in results.items()
        if expected_aliases[key][1] == "train_development"
        and row["exact_name_benchmark_member"]
    )
    evaluation_hits = sorted(
        row["repository"]
        for key, row in results.items()
        if expected_aliases[key][1] == "evaluation"
        and row["exact_name_benchmark_member"]
    )
    evaluation_counts = {
        split: sum(group["reserved_split"] == split for group in evaluation.values())
        for split in sorted(EVALUATION_SPLITS)
    }
    return {
        "format": "reserved_source_benchmark_reconciliation_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": (
            "no_known_alias_hits_for_prospective_evaluation_groups"
            if not evaluation_hits else "prospective_evaluation_benchmark_hits_found"
        ),
        "dataset": benchmark["dataset"],
        "revision": benchmark["revision"],
        "counts": {
            "train_development_groups": len(training),
            "train_development_aliases": sum(len(group["aliases"]) for group in training.values()),
            "validation_groups": evaluation_counts["validation"],
            "decision_holdout_groups": evaluation_counts["decision_holdout"],
            "prospective_evaluation_aliases": sum(
                len(group["aliases"]) for group in evaluation.values()
            ),
            "queried_aliases": len(results),
            "exact_name_matches": sum(
                row["exact_name_benchmark_member"] for row in results.values()
            ),
            "prospective_evaluation_exact_name_matches": len(evaluation_hits),
        },
        "train_development_groups": [
            {
                "source_group_id": group["source_group_id"],
                "known_repository_aliases": sorted(group["aliases"]),
            }
            for _, group in sorted(training.items())
        ],
        "prospective_evaluation_groups": [
            {
                "source_group_id": group["source_group_id"],
                "reserved_split": group["reserved_split"],
                "known_repository_aliases": sorted(group["aliases"]),
            }
            for _, group in sorted(evaluation.items())
        ],
        "training_exact_name_matches": training_hits,
        "prospective_evaluation_exact_name_matches": evaluation_hits,
        "source_eligibility_established": False,
        "evaluation_groups_eligible": False,
        "decision_groups_sealed": False,
        "training_ready": False,
        "limitations": [
            "Counts cover exact known repository aliases in one pinned benchmark dataset only.",
            "No benchmark rows, issues, fixes, tests, patches, or answers were retrieved.",
            "No match does not establish absence from other benchmarks, unknown aliases, forks, vendored code, or prior exposure.",
            "Licensing at candidate revisions, independent source lineage, semantic distinctness, family quality, and sealing remain unresolved.",
            "All reservations remain provisional; this reconciliation does not qualify any group.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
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
        "pinned_benchmark_assessment": BENCHMARK_ASSESSMENT,
    }
    inputs = {name: path.read_bytes() for name, path in paths.items()}
    decoded = {name: json.loads(data) for name, data in inputs.items()}
    result = reconcile(
        decoded["effective_train_reservation"],
        decoded["prospective_evaluation_reservation"],
        decoded["pinned_benchmark_assessment"],
    )
    result["input_sha256"] = {
        name: hashlib.sha256(data).hexdigest() for name, data in inputs.items()
    }
    result["auditor_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(json.dumps({
        "assessment": str(output),
        "status": result["status"],
        "counts": result["counts"],
        "source_eligibility_established": False,
        "training_ready": False,
    }, indent=2))
    return int(bool(result["prospective_evaluation_exact_name_matches"]))


if __name__ == "__main__":
    raise SystemExit(main())
