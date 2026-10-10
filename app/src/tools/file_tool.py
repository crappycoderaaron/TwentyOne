"""File and folder creation, sandboxed to the workspace (T3.3, F10).

- paths must be relative, without '..'
- the resolved path must stay inside the workspace (Path.is_relative_to, not a string prefix check)
- no symlinks anywhere along the path
- existing files are never overwritten unless overwrite=True
- writes are atomic (temp file + rename)
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path, PurePosixPath

from src.settings import get_settings

MAX_FILE_BYTES = 2 * 1024 * 1024
RESERVED_TOP = {".plans"}


class FileToolError(ValueError):
    pass


def workspace() -> Path:
    root = get_settings().paths.workspace_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def _parts(rel: str) -> tuple[str, ...]:
    if not rel or not rel.strip():
        raise FileToolError("path is empty")
    norm = rel.strip().replace("\\", "/")
    if norm.startswith("/") or (len(norm) > 1 and norm[1] == ":"):
        raise FileToolError("absolute paths are not allowed")
    parts = tuple(p for p in PurePosixPath(norm).parts if p not in ("", "."))
    if not parts:
        raise FileToolError("path is empty")
    if ".." in parts:
        raise FileToolError("'..' is not allowed in paths")
    return parts


def resolve(rel: str, *, allow_reserved: bool = False) -> Path:
    """Map a workspace-relative path to an absolute one, or raise FileToolError."""
    parts = _parts(rel)
    if parts[0] in RESERVED_TOP and not allow_reserved:
        raise FileToolError(f"'{parts[0]}' is reserved")
    root = workspace().resolve()
    cur = root
    for part in parts:
        cur = cur / part
        if cur.is_symlink():
            raise FileToolError(f"symlinks are not allowed ({Path(*parts).as_posix()})")
    target = root.joinpath(*parts)
    if not target.resolve().is_relative_to(root):
        raise FileToolError("path escapes the workspace")
    return target


def _rel(path: Path) -> str:
    return path.relative_to(workspace().resolve()).as_posix()


def create_folder(rel: str) -> dict:
    target = resolve(rel)
    if target.exists() and not target.is_dir():
        raise FileToolError(f"'{rel}' exists and is a file")
    target.mkdir(parents=True, exist_ok=True)
    return {"status": "ok", "action": "create_folder", "path": _rel(target)}


def create_file(rel: str, content: str = "", *, overwrite: bool = False, allow_reserved: bool = False) -> dict:
    data = content.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise FileToolError(f"content is {len(data)} bytes; limit is {MAX_FILE_BYTES}")
    target = resolve(rel, allow_reserved=allow_reserved)
    existed = target.exists()
    if existed and target.is_dir():
        raise FileToolError(f"'{rel}' is a folder")
    if existed and not overwrite:
        raise FileToolError(f"'{rel}' already exists; pass overwrite=true to replace it")
    target.parent.mkdir(parents=True, exist_ok=True)
    resolve(rel, allow_reserved=allow_reserved)  # re-check: parents created above must not be symlinks
    tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"status": "ok", "action": "create_file", "path": _rel(target), "bytes": len(data),
            "overwritten": existed}


def execute_action(action: dict) -> dict:
    """Run one {type, path, content?} action and return a result dict (never raises FileToolError)."""
    try:
        if action.get("type") == "create_folder":
            return create_folder(action.get("path", ""))
        if action.get("type") == "create_file":
            return create_file(action.get("path", ""), action.get("content", ""),
                               overwrite=bool(action.get("overwrite", False)))
        return {"status": "error", "error": f"unknown action type: {action.get('type')}"}
    except FileToolError as exc:
        return {"status": "error", "action": action.get("type"), "error": str(exc)}
