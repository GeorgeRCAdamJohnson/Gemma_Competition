"""Screen an existing train-only PR queue for multi-site repair candidates."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess

from .triage_public_repairs import REPOS
from .cpu_dataset_replay import SOURCE_RESERVATION_NAME


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QUEUE = ROOT / "Outputs" / "public-repair-triage-20261121-combined-v2" / "queue.json"
DEFAULT_RESERVATION = (ROOT / "Outputs" / "independent-discovery-reservation-20261121-v1"
                       / SOURCE_RESERVATION_NAME)
EXISTING_DEVELOPMENT = {"python-attrs/attrs", "pytest-dev/pluggy", "pallets/click"}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?:.*)$")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hunk_ranges(patch, expected_additions, expected_deletions):
    if not isinstance(patch, str) or not patch:
        raise ValueError("Missing or unavailable patch")
    hunks = []
    old_seen = new_seen = additions = deletions = 0

    def finish():
        if hunks and (old_seen != hunks[-1]["old_count"] or new_seen != hunks[-1]["new_count"]):
            raise ValueError("Incomplete hunk body")

    for line in patch.splitlines():
        match = HUNK.match(line)
        if match:
            finish()
            old_start, old_count, new_start, new_count = match.groups()
            hunks.append({"old_start": int(old_start), "old_count": int(old_count or 1),
                          "new_start": int(new_start), "new_count": int(new_count or 1)})
            old_seen = new_seen = 0
        elif line == r"\ No newline at end of file":
            if not hunks:
                raise ValueError("Unexpected newline marker")
        elif not hunks or not line or line[0] not in " +-":
            raise ValueError("Malformed patch")
        else:
            old_seen += line[0] != "+"
            new_seen += line[0] != "-"
            additions += line[0] == "+"
            deletions += line[0] == "-"
    finish()
    if not hunks or (additions, deletions) != (expected_additions, expected_deletions):
        raise ValueError("Patch is missing or disagrees with file change counts")
    return hunks


def api(endpoint):
    result = subprocess.run(["gh", "api", endpoint], capture_output=True, encoding="utf-8",
                            timeout=45, check=False)
    if result.returncode:
        raise RuntimeError(f"GitHub API failed ({endpoint}): {result.stderr.strip()[:500]}")
    return json.loads(result.stdout)


def identity_matches(candidate, detail):
    return (
        detail["number"] == candidate["number"]
        and detail["html_url"] == candidate["url"]
        and detail["merged_at"] == candidate["merged_at"]
        and detail["merge_commit_sha"] == candidate["merge_commit_sha"]
        and detail["base"]["repo"]["full_name"] == candidate["base"]["repo"]
        and detail["base"]["sha"] == candidate["base"]["sha"]
        and detail["head"]["sha"] == candidate["head"]["sha"]
        and detail["changed_files"] == candidate["changed_files"]
    )


def screen(candidate):
    repo, number = candidate["repository"], candidate["number"]
    endpoint = f"repos/{repo}/pulls/{number}"
    before = api(endpoint)
    if not identity_matches(candidate, before):
        raise ValueError("PR identity or revisions differ from the frozen queue")
    files = api(f"{endpoint}/files?per_page=100")
    after = api(endpoint)
    if not identity_matches(candidate, after):
        raise ValueError("PR identity or revisions changed during retrieval")
    if not isinstance(files, list) or len(files) != candidate["changed_files"]:
        raise ValueError("Incomplete changed-file listing")
    frozen = {f["filename"]: f for f in candidate["files"]}
    if len(frozen) != len(files) or {f["filename"] for f in files} != set(frozen):
        raise ValueError("Changed-file names differ from the frozen queue")
    for file in files:
        previous = frozen[file["filename"]]
        if any(file.get(k) != previous.get(k) for k in ("status", "additions", "deletions", "changes")):
            raise ValueError(f"File metadata differs: {file['filename']}")
    sources = []
    for file in files:
        if file["filename"] not in candidate["source_files"]:
            continue
        ranges = hunk_ranges(file.get("patch"), file["additions"], file["deletions"])
        sources.append({"path": file["filename"], "hunks": ranges,
                        "additions": file["additions"], "deletions": file["deletions"]})
    if not sources or len(sources) != len(candidate["source_files"]):
        raise ValueError("Incomplete source-file listing")
    hunk_count = sum(len(file["hunks"]) for file in sources)
    changed_lines = sum(file["additions"] + file["deletions"] for file in sources)
    return {
        "id": candidate["id"], "repository": repo, "number": number,
        "url": candidate["url"], "base": candidate["base"]["sha"],
        "head": candidate["head"]["sha"], "merge_commit": candidate["merge_commit_sha"],
        "source_files": sources, "source_file_count": len(sources),
        "source_hunk_count": hunk_count, "source_changed_lines": changed_lines,
        "multi_site_lead": hunk_count >= 2,
        "small_change_lead": changed_lines <= 40,
        "disposition": "quarantined_unverified_lead",
        "qualifying_family": False, "training_ready": False,
    }


def run_candidate(candidate):
    try:
        return screen(candidate)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError,
            RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"id": candidate["id"], "repository": candidate["repository"],
                "disposition": "screen_failed_quarantined", "error": str(exc),
                "qualifying_family": False, "training_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    parser.add_argument("--reservation", type=Path, default=DEFAULT_RESERVATION)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    queue_bytes, reservation_bytes = args.queue.read_bytes(), args.reservation.read_bytes()
    if reservation_bytes != DEFAULT_RESERVATION.read_bytes():
        raise ValueError("Only the current effective source reservation may authorize inspection")
    candidates = json.loads(queue_bytes)
    reservation = json.loads(reservation_bytes)
    groups = reservation["groups"]
    train = {alias.lower() for group in groups
             if group["effective_provisional_split"] == "train_development"
             and group["status"] == "provisional_unverified"
             for alias in group["known_repository_aliases"]}
    forbidden = {alias.lower() for group in groups
                 if group["effective_provisional_split"] != "train_development"
                 for alias in group["known_repository_aliases"]}
    allowed = {repo.lower() for repo in REPOS}
    train |= EXISTING_DEVELOPMENT
    ids = set()
    for candidate in candidates:
        repo = candidate["repository"].lower()
        if repo not in train or repo not in allowed or repo in forbidden:
            raise ValueError(f"Source group not approved for train-development inspection: {repo}")
        if candidate["id"] != f"{candidate['repository']}#{candidate['number']}" or candidate["id"] in ids:
            raise ValueError(f"Duplicate or invalid candidate: {candidate['id']}")
        if candidate["qualifying_family"] is not False or candidate["training_ready"] is not False:
            raise ValueError(f"Unexpected candidate status: {candidate['id']}")
        ids.add(candidate["id"])
    args.out.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(run_candidate, candidates))
    rows.sort(key=lambda row: (
        row["disposition"] != "quarantined_unverified_lead",
        not row.get("multi_site_lead", False), not row.get("small_change_lead", False),
        row.get("source_changed_lines", 0), row["id"],
    ))
    report = {
        "status": "quarantined_metadata_only_not_training_data",
        "input_queue_sha256": digest(queue_bytes),
        "reservation_sha256": digest(reservation_bytes),
        "input_candidates": len(candidates),
        "screened": sum(row["disposition"] == "quarantined_unverified_lead" for row in rows),
        "screen_failed": sum(row["disposition"] == "screen_failed_quarantined" for row in rows),
        "multi_site_leads": sum(row.get("multi_site_lead", False) for row in rows),
        "qualifying_families": 0, "training_ready": False,
        "limitations": [
            "PR hunk shape and <=40 source-line preference are heuristics, not quality or proof of required edits.",
            "PR base/head diff may differ from actual merge-parent diff; verify revisions before replay.",
            "Lineage, licenses, security, overlap, distinct families and executable gates remain unresolved.",
            "File patches are processed in memory; no patch text is saved.",
        ],
        "candidates": rows,
    }
    data = (json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode()
    (args.out / "report.json").write_bytes(data)
    print(json.dumps({key: value for key, value in report.items() if key != "candidates"}, indent=2))


if __name__ == "__main__":
    main()
