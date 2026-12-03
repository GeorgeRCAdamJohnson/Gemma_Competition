import json

import pytest

from train import rank_repair_hunks as screen
from train.rank_repair_hunks import hunk_ranges


def test_explicit_old_policy_cannot_bypass_current_quarantine(tmp_path, monkeypatch):
    queue, old, current, output = (tmp_path / name for name in ("queue.json", "old.json", "current.json", "output"))
    queue.write_text("[]", encoding="utf-8")
    old.write_text('{"groups": []}', encoding="utf-8")
    current.write_text('{"groups": [], "policy": "current"}', encoding="utf-8")
    monkeypatch.setattr(screen, "DEFAULT_RESERVATION", current)
    monkeypatch.setattr("sys.argv", [
        "rank", "--queue", str(queue), "--reservation", str(old), "--out", str(output),
    ])
    with pytest.raises(ValueError, match="current effective source reservation"):
        screen.main()
    assert not output.exists()


def test_counts_multiple_hunks_including_zero_length_ranges():
    patch = "@@ -1,2 +1,2 @@\n a\n-old\n+new\n@@ -8,0 +9,2 @@\n+one\n+two\n"
    assert hunk_ranges(patch, 3, 1) == [
        {"old_start": 1, "old_count": 2, "new_start": 1, "new_count": 2},
        {"old_start": 8, "old_count": 0, "new_start": 9, "new_count": 2},
    ]


@pytest.mark.parametrize("patch,additions,deletions", [
    ("", 1, 0),
    ("@@ -1,2 +1,2 @@\n-old\n+new\n", 1, 1),
    ("@@ -1 +1 @@\n-old\n+new\n", 2, 1),
    ("@@ -1 +1 @@\n-old\n+new\n... truncated", 1, 1),
])
def test_rejects_missing_or_incomplete_patches(patch, additions, deletions):
    with pytest.raises(ValueError):
        hunk_ranges(patch, additions, deletions)


def test_screen_retains_quarantine_and_does_not_export_patch(monkeypatch):
    candidate = {
        "id": "pallets/click#123", "repository": "pallets/click", "number": 123,
        "url": "https://example.test/123", "merged_at": "2025-01-01",
        "merge_commit_sha": "merge", "base": {"repo": "pallets/click", "sha": "base"},
        "head": {"sha": "head"}, "changed_files": 1,
        "files": [{"filename": "src/click/example.py", "status": "modified",
                   "additions": 2, "deletions": 2, "changes": 4}],
        "source_files": ["src/click/example.py"],
    }
    detail = {
        "number": 123, "html_url": candidate["url"], "merged_at": candidate["merged_at"],
        "merge_commit_sha": "merge", "base": {"repo": {"full_name": "pallets/click"}, "sha": "base"},
        "head": {"sha": "head"}, "changed_files": 1,
    }
    files = [{**candidate["files"][0],
              "patch": "@@ -1 +1 @@\n-a\n+b\n@@ -5 +5 @@\n-c\n+d\n"}]
    monkeypatch.setattr(screen, "api", lambda endpoint: files if "/files?" in endpoint else detail)
    result = screen.screen(candidate)
    assert result["multi_site_lead"] is True
    assert result["source_hunk_count"] == 2
    assert result["training_ready"] is False
    assert "patch" not in repr(result)

    detail["head"]["sha"] = "changed"
    with pytest.raises(ValueError, match="revisions differ"):
        screen.screen(candidate)
