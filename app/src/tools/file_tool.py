"""
File and folder creation tool.

The AI outputs a JSON action, this module executes it safely.
All paths are sandboxed inside WORKSPACE_DIR — the AI cannot
write outside the workspace, protecting your system.

On the host, workspace/ is mounted from ./workspace/ in your repo.
This means files created by the AI appear in your project folder
in Rider immediately — no restart needed.
"""

import json
from pathlib import Path
from src.config import WORKSPACE_DIR


class PathEscapeError(Exception):
    pass


def safe_resolve(relative_path: str) -> Path:
    """
    Resolves a relative path within WORKSPACE_DIR.
    Raises PathEscapeError if the path tries to escape the workspace
    (e.g. using ../../ to reach system directories).
    """
    target = (WORKSPACE_DIR / relative_path).resolve()
    if not str(target).startswith(str(WORKSPACE_DIR.resolve())):
        raise PathEscapeError(
            f"Path '{relative_path}' resolves outside workspace. Rejected."
        )
    return target


def create_folder(relative_path: str) -> dict:
    """Creates a folder (and any missing parents) inside workspace."""
    try:
        target = safe_resolve(relative_path)
        target.mkdir(parents=True, exist_ok=True)
        return {"status": "ok", "action": "create_folder", "path": str(target)}
    except PathEscapeError as e:
        return {"status": "error", "action": "create_folder", "error": str(e)}
    except Exception as e:
        return {"status": "error", "action": "create_folder", "error": str(e)}


def create_file(relative_path: str, content: str = "") -> dict:
    """Creates a file with optional content inside workspace."""
    try:
        target = safe_resolve(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {
            "status": "ok",
            "action": "create_file",
            "path": str(target),
            "bytes_written": len(content.encode("utf-8")),
        }
    except PathEscapeError as e:
        return {"status": "error", "action": "create_file", "error": str(e)}
    except Exception as e:
        return {"status": "error", "action": "create_file", "error": str(e)}


def execute_action(action: dict) -> dict:
    """
    Executes a single file action dict.
    Expected shape:
      {"type": "create_folder", "path": "MyProject/src"}
      {"type": "create_file",   "path": "MyProject/src/main.py", "content": "..."}
    """
    action_type = action.get("type")
    path = action.get("path", "")
    content = action.get("content", "")

    if action_type == "create_folder":
        return create_folder(path)
    elif action_type == "create_file":
        return create_file(path, content)
    else:
        return {"status": "error", "error": f"Unknown action type: {action_type}"}
