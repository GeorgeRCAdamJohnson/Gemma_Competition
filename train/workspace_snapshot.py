"""Content-address a local workspace tree; not an atomic or security boundary."""

import hashlib
import json
import os
from pathlib import Path
import stat


def workspace_snapshot(root):
    """Hash file content, modes and directories; reject symlinks and special files."""
    root = Path(root)
    root_info = root.lstat()
    if (not stat.S_ISDIR(root_info.st_mode)
            or getattr(root_info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise ValueError(f"Workspace must be a non-link directory: {root}")
    entries = [{"parts": [], "type": "directory", "mode": stat.S_IMODE(root_info.st_mode)}]

    def signature(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns

    def visit(directory, parts):
        with os.scandir(directory) as scan:
            children = sorted(scan, key=lambda item: item.name)
        for child in children:
            child_parts = (*parts, child.name)
            info = os.stat(child.path, follow_symlinks=False)
            if (stat.S_ISLNK(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
                raise ValueError(f"Workspace contains a link or reparse point: {child.path}")
            if stat.S_ISDIR(info.st_mode):
                entries.append({"parts": list(child_parts), "type": "directory",
                                "mode": stat.S_IMODE(info.st_mode)})
                visit(child.path, child_parts)
            elif stat.S_ISREG(info.st_mode):
                digest = hashlib.sha256()
                with open(child.path, "rb") as source:
                    opened = os.fstat(source.fileno())
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(chunk)
                    closed = os.fstat(source.fileno())
                current = os.stat(child.path, follow_symlinks=False)
                if (signature(info) != signature(opened) or signature(opened) != signature(closed)
                        or signature(closed) != signature(current)
                        or info.st_mode != current.st_mode or opened.st_mode != closed.st_mode):
                    raise ValueError(f"Workspace file changed while hashing: {child.path}")
                entries.append({"parts": list(child_parts), "type": "file",
                                "mode": stat.S_IMODE(info.st_mode), "size": info.st_size,
                                "sha256": digest.hexdigest()})
            else:
                raise ValueError(f"Workspace contains a special file: {child.path}")

    visit(root, ())
    raw = json.dumps(entries, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"algorithm": "sha256-tree-v1", "sha256": hashlib.sha256(raw).hexdigest(), "entries": entries}
