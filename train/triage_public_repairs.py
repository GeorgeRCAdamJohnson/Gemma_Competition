"""Bounded public-PR metadata triage; output is not training data."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import threading

from .cpu_dataset_replay import source_reservation


ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / "Outputs" / "independent-discovery-reservation-20261121-v1"
REPOS = {
    "python-attrs/attrs": ("src/attr/", "src/attrs/"),
    "pytest-dev/pluggy": ("src/pluggy/",),
    "pallets/click": ("src/click/",),
    "pypa/packaging": ("src/packaging/",),
    "dateutil/dateutil": ("dateutil/", "src/dateutil/"),
    "python-humanize/humanize": ("src/humanize/", "humanize/"),
    "python-babel/babel": ("babel/", "src/babel/"),
    "Suor/funcy": ("funcy/",),
    "pyeve/cerberus": ("cerberus/",),
    "ianare/exif-py": ("exifread/",),
}
WINDOW = "2024-01-01..2025-12-31"
LIMIT = 20
MAX_FILES = 100
KNOWN = {
    ("python-attrs/attrs", 1513), ("pytest-dev/pluggy", 646),
    ("pallets/click", 3884), ("python-humanize/humanize", 479),
    ("pypa/packaging", 1531), ("dateutil/dateutil", 1583),
    ("python-babel/babel", 1428),
}
SECURITY = re.compile(
    r"\b(?:security|privacy|vulnerab\w*|cve(?:-\d+)?|xss|csrf|"
    r"ssrf|rce|injection|credential\w*|password\w*|secret\w*|"
    r"authentication|authorization|authorisation|unauthorized|"
    r"path.traversal|directory.traversal|sensitive.data|personal.data|"
    r"access.control|exploit\w*|leak\w*|private.key|api.key)\b", re.I
)
BUG = re.compile(r"\b(?:fix(?:es|ed|ing)?|bug|regression|incorrect|wrong)\b", re.I)
EDGE = re.compile(
    r"\b(?:empty|none|null|default|boundary|edge|overflow|missing|"
    r"incorrect|wrong|preserv\w*|regression|nested|invalid)\b", re.I
)
LOCK = threading.Lock()
CALLS = {}


def merged_window(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.\.\d{4}-\d{2}-\d{2}", value):
        raise argparse.ArgumentTypeError("Use an inclusive YYYY-MM-DD..YYYY-MM-DD window")
    start, end = value.split("..")
    try:
        dates = [datetime.strptime(day, "%Y-%m-%d") for day in (start, end)]
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if dates[0] > dates[1]:
        raise argparse.ArgumentTypeError("Merged window starts after its end")
    return value


def search_limit(value):
    try:
        limit = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Search limit must be an integer from 1 to 100") from error
    if not 1 <= limit <= 100:
        raise argparse.ArgumentTypeError("Search limit must be from 1 to 100")
    return limit


def api(endpoint, jq, fields=()):
    args = ["gh", "api"]
    if fields:
        args += ["-X", "GET", endpoint]
        for field in fields:
            args += ["-f", field]
    else:
        args.append(endpoint)
    args += ["--jq", jq]
    with LOCK:
        CALLS[endpoint.split("?")[0]] = CALLS.get(endpoint.split("?")[0], 0) + 1
    result = subprocess.run(args, text=True, encoding="utf-8", capture_output=True, timeout=45)
    if result.returncode:
        raise RuntimeError(f"GitHub API failed for {endpoint}: {result.stderr.strip()[:500]}")
    return json.loads(result.stdout)


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def known_ids():
    ids = set(KNOWN)
    for group in json.loads((PRIOR / "train-search-sample.json").read_text(encoding="utf-8")):
        ids.update((group["repo"], item["number"]) for item in group["sample"])
    return ids


def categorize_files(repo, files):
    source, tests = [], []
    for item in files:
        name = item["filename"]
        low = name.lower()
        is_test = (low.startswith(("tests/", "testing/", "test/"))
                   or "/tests/" in low or "/testing/" in low
                   or low.rsplit("/", 1)[-1].startswith("test_"))
        if low.endswith(".py") and is_test:
            tests.append(item)
        elif low.endswith(".py") and any(low.startswith(p) for p in REPOS[repo]):
            source.append(item)
    return source, tests


def candidate(repo, item, known, repository):
    num = item["number"]
    identity = {"id": f"{repo}#{num}", "repository": repo, "number": num,
                "url": item["html_url"], "title": item["title"]}
    def reject(reason):
        return {**identity, "disposition": "rejected", "reason": reason}
    def quarantine(reason):
        return {**identity, "disposition": "quarantined", "reason": reason}
    if (repo, num) in known:
        return reject("Previously inspected or exposed in an earlier search sample; not re-fetched.")
    if repository["private"] or repository["fork"] or repository["full_name"] != repo:
        return quarantine("Canonical repository is private, a fork, or differs from the allowlist.")
    if not repository["license_notice_present"]:
        return quarantine("Repository license notice unavailable.")
    text = " ".join([item["title"] or "", item["body"] or ""] +
                    [label["name"] for label in item["labels"]])
    match = SECURITY.search(text)
    if match:
        return quarantine("Potential security/privacy topic in PR metadata: " + match.group(0))
    if not BUG.search(item["title"] or ""):
        return reject("Search matched the body only; title gives no explicit fix/bug/regression signal.")
    detail = api(
        f"repos/{repo}/pulls/{num}",
        "{number,html_url,merged_at,merge_commit_sha,changed_files,additions,deletions,"
        "base:{sha:.base.sha,repo:.base.repo.full_name},head:{sha:.head.sha}}",
    )
    if (detail["number"] != num or detail["base"]["repo"] != repo or
            detail["html_url"] != identity["url"] or not detail["merged_at"] or
            not detail["merge_commit_sha"]):
        return quarantine("PR identity, base repository, merge timestamp, or merge SHA could not be verified.")
    identity.update({k: detail[k] for k in ("merged_at", "merge_commit_sha", "base", "head",
                                             "changed_files", "additions", "deletions")})
    if detail["changed_files"] > MAX_FILES:
        return quarantine("Changed-file count exceeds the bounded complete file-list limit.")
    files = api(
        f"repos/{repo}/pulls/{num}/files?per_page={MAX_FILES}",
        "[.[] | {filename,status,additions,deletions,changes,previous_filename}]",
    )
    if len(files) != detail["changed_files"]:
        return quarantine("File listing is incomplete relative to PR changed_files.")
    identity["files"] = files
    match = SECURITY.search(" ".join(f["filename"] for f in files))
    if match:
        return quarantine("Potential security/privacy topic in changed path: " + match.group(0))
    source, tests = categorize_files(repo, files)
    identity.update(source_files=[f["filename"] for f in source],
                    test_files=[f["filename"] for f in tests])
    if not source:
        return reject("No changed Python product-source file in the known repository source roots; tests-only/non-source excluded.")
    if not any(f["status"] in ("added", "modified", "renamed") and f["additions"] > 0 for f in tests):
        return reject("No added/modified Python test with added lines; no observable regression-test evidence.")
    multi = len(source) >= 2
    score = (20 if multi else 10) + 3
    if EDGE.search(text):
        score += 2
    if len(files) <= 8 and detail["additions"] + detail["deletions"] <= 300:
        score += 2
    return {
        **identity,
        "disposition": "ranked_quarantine_pending_independence_and_gates",
        "triage_category": "multi_file_coordination_lead" if multi else "single_file_edge_contract_lead",
        "rank_score": score,
        "license_notice": repository["license_notice"],
        "regression_evidence": "Python test additions only; test semantics and behavioral regression unverified.",
        "limitations": [
            "File count does not prove multiple files are required or definition/caller coordination.",
            "Security/privacy screening is heuristic, not clearance.",
            "Fork/lineage, benchmark and semantic overlap are unverified; quarantined until adjudicated.",
            "The license notice is default-branch metadata, not revision-specific legal clearance.",
            "No baseline, positive, negative, native edit, or independent regression gate has run.",
            "A PR is a lead, not a distinct or qualifying family.",
        ],
        "qualifying_family": False,
        "training_ready": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="New, nonexistent output directory")
    parser.add_argument("--exclude-summary", action="append", default=[],
                        help="Exclude all identifiers from a prior batch summary")
    parser.add_argument("--title-only", action="store_true", help="Require the query term in the title")
    parser.add_argument("--query-term", choices=("fix", "bug", "regression", "incorrect", "wrong"),
                        default="fix", help="Bounded search term; candidate title screening is unchanged")
    parser.add_argument("--repository", choices=REPOS, action="append",
                        help="Restrict acquisition to selected allowlisted repositories")
    parser.add_argument("--merged-window", type=merged_window, default=WINDOW)
    parser.add_argument("--limit", type=search_limit, default=LIMIT,
                        help="Results per repository, one page only (1-100)")
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=6,
                        help="Maximum concurrent PR detail requests (1-6; default 6)")
    args = parser.parse_args()
    reservation_path, reservation = source_reservation(PRIOR)
    groups = reservation["groups"]
    allowed = {g["source_group_id"] for g in groups
               if g["effective_provisional_split"] == "train_development" and g["status"] != "quarantined"}
    selected_repos = list(dict.fromkeys(args.repository or [repo for repo in REPOS if repo in allowed]))
    if not selected_repos or not set(selected_repos) <= allowed:
        raise RuntimeError("The selected allowlist intersects reserved or quarantined groups.")
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    notices = out / "notices"
    notices.mkdir()
    known = known_ids()
    for path in args.exclude_summary:
        old = json.loads(Path(path).read_text(encoding="utf-8"))
        for search in old["searches"]:
            for identity in search["returned_ids_in_api_order"]:
                repo, number = identity.rsplit("#", 1)
                known.add((repo, int(number)))
    forbidden = {alias.lower() for g in groups if g["effective_provisional_split"] != "train_development"
                 for alias in g["known_repository_aliases"]}
    if set(r.lower() for r in selected_repos) & forbidden:
        raise RuntimeError("The fixed allowlist intersects reserved or quarantined groups.")
    repositories, searches, samples = {}, [], []
    for repo in selected_repos:
        info = api(f"repos/{repo}", "{full_name,private,fork,license:.license.spdx_id}")
        lic = api(f"repos/{repo}/license", "{path,html_url,content,encoding,license:.license.spdx_id}")
        notice_bytes = base64.b64decode(lic["content"], validate=False) if lic["encoding"] == "base64" else b""
        notice_name = repo.replace("/", "--") + ".txt"
        with (notices / notice_name).open("xb") as handle:
            handle.write(notice_bytes)
        info["license_notice_present"] = bool(notice_bytes)
        info["license_notice_verified"] = bool(notice_bytes and lic["license"] not in (None, "", "NOASSERTION"))
        info["license_notice"] = {"spdx": lic["license"], "repository_spdx": info["license"],
                                  "path": lic["path"], "url": lic["html_url"],
                                  "local_file": f"notices/{notice_name}",
                                  "sha256": hashlib.sha256(notice_bytes).hexdigest(),
                                  "scope": "repository default-branch notice; confirm at selected revision and preserve all notices"}
        if repo == "pypa/packaging":
            supplements = []
            for filename in ("LICENSE.BSD", "LICENSE.APACHE"):
                license_file = api(f"repos/{repo}/contents/{filename}", "{path,html_url,content,encoding}")
                content = base64.b64decode(license_file["content"], validate=False)
                name = repo.replace("/", "--") + "--" + filename + ".txt"
                with (notices / name).open("xb") as handle:
                    handle.write(content)
                supplements.append({"path": filename, "url": license_file["html_url"],
                                    "local_file": f"notices/{name}",
                                    "sha256": hashlib.sha256(content).hexdigest()})
            info["license_notice"]["referenced_license_files"] = supplements
        repositories[repo] = info
        query = (f"repo:{repo} is:pr is:merged {args.query_term} "
                 f"{'in:title ' if args.title_only else ''}merged:{args.merged_window}")
        result = api(
            "search/issues",
            "{total_count,incomplete_results,items:[.items[] | {number,html_url,title,body,labels:[.labels[] | {name}]}]}",
            [f"q={query}", f"per_page={args.limit}", "page=1", "sort=updated", "order=desc"],
        )
        if result["incomplete_results"]:
            raise RuntimeError(f"Incomplete GitHub search for {repo}")
        searches.append({"repository": repo, "query": query, "sort": "updated", "order": "desc",
                         "page": 1, "per_page": args.limit, "total_count": result["total_count"],
                         "returned_count": len(result["items"]),
                         "returned_ids_in_api_order": [f"{repo}#{i['number']}" for i in result["items"]]})
        samples.extend((repo, item) for item in result["items"])
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(lambda x: candidate(x[0], x[1], known, repositories[x[0]]), samples))
    queue = sorted((r for r in records if r["disposition"].startswith("ranked_")),
                   key=lambda r: (-r["rank_score"], r["repository"], r["number"]))
    for index, row in enumerate(queue, 1):
        row["rank"] = index
    exclusions = [r for r in records if r not in queue]
    summary = {
        "format": "public-merged-python-fix-metadata-triage-v1",
        "created_utc_environment_clock_untrusted": datetime.now(timezone.utc).isoformat(),
        "status": "ranked_unverified_quarantined_not_training_data",
        "effective_reservation_sha256": hashlib.sha256(reservation_path.read_bytes()).hexdigest(),
        "query_limits": {"repositories": selected_repos, "window_inclusive": args.merged_window,
                         "searches_per_repo": 1, "max_results_per_repo": args.limit,
                         "max_changed_files_for_complete_list": MAX_FILES, "workers": args.workers,
                         "rationale": "Explicit merge window, per-group result limit and a 100-file cap bound API and review cost; no pagination beyond first search page."},
        "searches": searches, "repositories": repositories,
        "counts": {"sampled": len(records), "ranked_unverified_quarantined": len(queue),
                   "rejected": sum(r["disposition"] == "rejected" for r in exclusions),
                   "other_quarantined": sum(r["disposition"] == "quarantined" for r in exclusions),
                   "multi_file_leads": sum(r["triage_category"] == "multi_file_coordination_lead" for r in queue),
                   "single_file_leads": sum(r["triage_category"] == "single_file_edge_contract_lead" for r in queue),
                   "qualifying_families": 0},
        "ranking": "Heuristic: multi-source-file 20 vs single 10; changed test 3; edge/contract title/body keywords 2; <=8 changed files and <=300 changed lines 2. Ties by repository and PR number; not quality or coordination proof.",
        "previous_exposure": "All IDs in the previous four-group search sample, the seven previously inspected PRs and every specified earlier summary are excluded before PR detail requests.",
        "independence": "None asserted. Exact names/non-fork metadata do not establish benchmark or source-lineage independence. All ranked leads quarantined pending adjudication.",
        "api_call_counts": dict(sorted(CALLS.items())),
    }
    write_json(out / "queue.json", queue)
    write_json(out / "exclusions.json", exclusions)
    write_json(out / "summary.json", summary)
    print(json.dumps(summary["counts"]))


if __name__ == "__main__":
    main()
