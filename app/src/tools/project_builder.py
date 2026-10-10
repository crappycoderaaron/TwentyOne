"""Two-pass, resumable project builder (Phase 4).

1. plan(request, name)        -> schema-constrained JSON plan saved to workspace/.plans/<id>.json; nothing written yet
2. approve(id, edits)         -> one model call per file, manifest updated after every file (runs in the background)
3. resume(id)                 -> continues pending/failed files after a crash or restart

Uses Ollama structured output (`format` = JSON schema), not tool calling (D-006).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, Field, ValidationError

from src import llm
from src.settings import get_settings
from src.tools import file_tool

log = logging.getLogger("twentyone.project")

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
EMPTY_OK = ("__init__.py", ".gitkeep", ".keep")

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "purpose": {"type": "string"}},
                "required": ["path", "purpose"],
            },
        },
    },
    "required": ["summary", "files"],
}
FILE_SCHEMA = {"type": "object", "properties": {"content": {"type": "string"}}, "required": ["content"]}


class ProjectError(ValueError):
    status_code = 400


class Conflict(ProjectError):
    status_code = 409


class NotFound(ProjectError):
    status_code = 404


class PlanFile(BaseModel):
    path: str = Field(min_length=1, max_length=200)
    purpose: str = Field(min_length=1, max_length=400)


class Plan(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    files: list[PlanFile] = Field(min_length=1)


_active: set[str] = set()
_active_lock = threading.Lock()


def _plans_dir() -> Path:
    s = get_settings()
    d = file_tool.workspace() / s.project.plans_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _manifest_path(plan_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", plan_id or ""):
        raise NotFound(f"plan '{plan_id}' not found")
    return _plans_dir() / f"{plan_id}.json"


def _save(m: dict) -> None:
    m["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    path = _manifest_path(m["plan_id"])
    tmp = path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
    stored = {k: v for k, v in m.items() if k != "worker_running"}  # runtime-only flag
    tmp.write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load(plan_id: str) -> dict:
    path = _manifest_path(plan_id)
    if not path.is_file():
        raise NotFound(f"plan '{plan_id}' not found")
    m = json.loads(path.read_text(encoding="utf-8"))
    with _active_lock:
        m["worker_running"] = plan_id in _active
    return m


def list_plans() -> list[dict]:
    out = []
    for p in sorted(_plans_dir().glob("*.json")):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
            out.append({k: m.get(k) for k in ("plan_id", "project_name", "status", "updated")})
        except (OSError, json.JSONDecodeError):
            continue
    return out


def _check_files(files: list[PlanFile]) -> list[str]:
    """Return problems with a file list (empty list means valid)."""
    s = get_settings().project
    problems, seen = [], set()
    if len(files) > s.max_files:
        problems.append(f"{len(files)} files is over the limit of {s.max_files}")
    for f in files:
        p = f.path.strip().replace("\\", "/")
        parts = PurePosixPath(p).parts
        if p.startswith("/") or ".." in parts or not parts or p.endswith("/"):
            problems.append(f"bad path '{f.path}' (must be a relative file path without '..')")
        key = PurePosixPath(p).as_posix().lower()
        if key in seen:
            problems.append(f"duplicate path '{f.path}'")
        seen.add(key)
    return problems


def _ask_json(messages: list[dict], schema: dict, model_cls, validate, max_tokens: int):
    """Call the project role with a JSON schema; retry with the error until valid or out of attempts."""
    s = get_settings().project
    last_err = "no attempts made"
    msgs = list(messages)
    for attempt in range(1, s.max_attempts + 1):
        out = llm.chat(s.role, msgs, format=schema, max_tokens=max_tokens)
        try:
            obj = model_cls.model_validate(json.loads(out.text))
            problems = validate(obj)
            if not problems:
                return obj, out, attempt
            last_err = "; ".join(problems)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_err = f"invalid JSON for the schema: {str(exc)[:300]}"
        log.warning("attempt %d rejected: %s", attempt, last_err)
        msgs = msgs + [{"role": "assistant", "content": out.text[:4000]},
                       {"role": "user", "content": f"That was rejected: {last_err}. Return corrected JSON only."}]
    raise ProjectError(f"model output still invalid after {s.max_attempts} attempts: {last_err}")


def plan(request: str, project_name: str) -> dict:
    s = get_settings()
    if not NAME_RE.match(project_name or ""):
        raise ProjectError("project_name must be 1-64 chars: letters, digits, '.', '_' or '-', starting alphanumeric")
    if not request or not request.strip():
        raise ProjectError("request is empty")
    messages = [
        {"role": "system", "content": (
            "You plan small software projects. Return JSON only: a one-paragraph `summary` and `files`, a list of "
            f"text files (at most {s.project.max_files}) with `path` relative to the project root and a one-line "
            "`purpose`. Include a README.md. No binary files, no lock files, no node_modules or build output.")},
        {"role": "user", "content": f"Project name: {project_name}\nRequest: {request.strip()}"},
    ]
    p, out, attempts = _ask_json(messages, PLAN_SCHEMA, Plan, lambda obj: _check_files(obj.files), 2048)
    project_dir = file_tool.workspace() / project_name
    m = {
        "plan_id": uuid.uuid4().hex[:12],
        "project_name": project_name,
        "request": request.strip(),
        "summary": p.summary,
        "status": "planned",
        "model": out.model,
        "plan_attempts": attempts,
        "folder_existed": project_dir.exists(),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "files": [{"path": f.path.strip().replace("\\", "/"), "purpose": f.purpose.strip(), "status": "pending",
                   "attempts": 0, "bytes": 0, "error": None} for f in p.files],
    }
    _save(m)
    return m


def _strip_fences(text: str) -> str:
    t = text.strip("\n")
    if t.startswith("```") and t.rstrip().endswith("```"):
        lines = t.splitlines()
        return "\n".join(lines[1:-1]) + "\n"
    return text


def _context_of_written(m: dict, budget: int) -> str:
    root = file_tool.workspace() / m["project_name"]
    parts, used = [], 0
    for f in m["files"]:
        if f["status"] != "done":
            continue
        try:
            body = (root / f["path"]).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        block = f"--- {f['path']} ---\n{body}\n"
        if used + len(block) > budget:
            break
        parts.append(block)
        used += len(block)
    return "".join(parts)


def _generate_file(m: dict, f: dict, overwrite: bool) -> None:
    s = get_settings().project
    tree = "\n".join(f"- {x['path']}: {x['purpose']}" for x in m["files"])
    written = _context_of_written(m, s.context_chars)
    messages = [
        {"role": "system", "content": (
            "You write one file of a project at a time. Return JSON {\"content\": \"...\"} holding the complete "
            "file content exactly as it should be saved. No markdown fences, no commentary.")},
        {"role": "user", "content": (
            f"Project: {m['project_name']}\nRequest: {m['request']}\nSummary: {m['summary']}\n\nFiles:\n{tree}\n\n"
            + (f"Already written:\n{written}\n" if written else "")
            + f"Write the file `{f['path']}` (purpose: {f['purpose']}).")},
    ]

    def validate(obj):
        if len(obj.content) > s.max_file_chars:
            return [f"content is {len(obj.content)} chars; limit {s.max_file_chars}"]
        if not obj.content.strip() and not f["path"].endswith(EMPTY_OK):
            return ["content is empty"]
        return []

    class FileOut(BaseModel):
        content: str

    obj, out, attempts = _ask_json(messages, FILE_SCHEMA, FileOut, validate, s.file_num_predict)
    rel = f"{m['project_name']}/{f['path']}"
    allow = overwrite or f.get("written_by_plan", False)
    result = file_tool.create_file(rel, _strip_fences(obj.content), overwrite=allow)
    f.update(status="done", attempts=f["attempts"] + attempts, bytes=result["bytes"], error=None,
             written_by_plan=True)


def _run(plan_id: str, overwrite: bool) -> None:
    try:
        m = load(plan_id)
        m["status"] = "running"
        _save(m)
        for f in m["files"]:
            if f["status"] == "done":
                continue
            try:
                _generate_file(m, f, overwrite)
            except Exception as exc:  # keep going: one bad file must not lose the rest
                f.update(status="failed", attempts=f["attempts"] + 1, error=str(exc)[:500])
                log.warning("file %s failed: %s", f["path"], exc)
            _save(m)
        failed = [f for f in m["files"] if f["status"] != "done"]
        m["status"] = "done" if not failed else "partial"
        _save(m)
    except Exception as exc:
        log.exception("project %s stopped", plan_id)
        try:
            m = load(plan_id)
            m.update(status="failed", error=str(exc)[:500])
            _save(m)
        except Exception:
            pass
    finally:
        with _active_lock:
            _active.discard(plan_id)


def _start(plan_id: str, overwrite: bool, background: bool) -> dict:
    with _active_lock:
        if plan_id in _active:
            raise Conflict("this plan is already being generated")
        _active.add(plan_id)
    if background:
        threading.Thread(target=_run, args=(plan_id, overwrite), name=f"project-{plan_id}", daemon=True).start()
    else:
        _run(plan_id, overwrite)
    return load(plan_id)


def approve(plan_id: str, *, files: list[dict] | None = None, remove: list[str] | None = None,
            overwrite: bool = False, background: bool = True) -> dict:
    m = load(plan_id)
    if m["status"] not in ("planned",):
        raise Conflict(f"plan is '{m['status']}'; use /resume to continue it")
    if files is not None:
        new = [PlanFile.model_validate(x) for x in files]
        problems = _check_files(new)
        if problems:
            raise ProjectError("; ".join(problems))
        m["files"] = [{"path": f.path.strip().replace("\\", "/"), "purpose": f.purpose.strip(), "status": "pending",
                       "attempts": 0, "bytes": 0, "error": None} for f in new]
    if remove:
        drop = {r.strip().replace("\\", "/") for r in remove}
        m["files"] = [f for f in m["files"] if f["path"] not in drop]
    if not m["files"]:
        raise ProjectError("the plan has no files left")
    if m.get("folder_existed") and not overwrite:
        log.info("project folder existed before planning; existing files will not be replaced")
    m["status"] = "approved"
    _save(m)
    return _start(plan_id, overwrite, background)


def resume(plan_id: str, *, overwrite: bool = False, background: bool = True) -> dict:
    m = load(plan_id)
    if m["status"] == "planned":
        raise Conflict("plan is not approved yet; call /approve first")
    if m["status"] == "done":
        return m
    for f in m["files"]:
        if f["status"] == "failed":
            f["status"] = "pending"
    _save(m)
    return _start(plan_id, overwrite, background)
