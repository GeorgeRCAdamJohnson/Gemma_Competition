import os
import stat

import pytest

from train.workspace_snapshot import workspace_snapshot


def test_snapshot_tracks_all_files_and_empty_directories(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "module.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    first = workspace_snapshot(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'changed'\n", encoding="utf-8")
    second = workspace_snapshot(tmp_path)
    (tmp_path / "empty").mkdir()
    third = workspace_snapshot(tmp_path)
    assert len({first["sha256"], second["sha256"], third["sha256"]}) == 3
    assert any(entry["parts"] == ["empty"] and entry["type"] == "directory" for entry in third["entries"])


def test_snapshot_is_independent_of_root_location(tmp_path):
    roots = [tmp_path / "first", tmp_path / "second"]
    for root in roots:
        root.mkdir()
        (root / "file.py").write_bytes(b"same\n")
    assert workspace_snapshot(roots[0])["sha256"] == workspace_snapshot(roots[1])["sha256"]


def test_snapshot_accepts_windows_executable_file(tmp_path):
    (tmp_path / "build.bat").write_bytes(b"echo test\n")
    assert workspace_snapshot(tmp_path)["entries"][-1]["parts"] == ["build.bat"]


def test_snapshot_tracks_file_mode(tmp_path):
    source = tmp_path / "file.py"
    source.write_text("data", encoding="utf-8")
    mode = stat.S_IMODE(source.stat().st_mode)
    original = workspace_snapshot(tmp_path)
    try:
        source.chmod(mode & ~stat.S_IWRITE)
        assert workspace_snapshot(tmp_path)["sha256"] != original["sha256"]
    finally:
        source.chmod(mode)


def test_snapshot_rejects_symlink(tmp_path):
    target = tmp_path / "target"
    target.write_text("data", encoding="utf-8")
    link = tmp_path / "link"
    try:
        os.symlink(target, link)
    except OSError as error:
        pytest.skip(f"Symlink creation unavailable: {error}")
    with pytest.raises(ValueError, match="link or reparse"):
        workspace_snapshot(tmp_path)


def test_snapshot_rejects_symlink_as_root(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Symlink creation unavailable: {error}")
    with pytest.raises(ValueError, match="non-link directory"):
        workspace_snapshot(link)
