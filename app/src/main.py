"""TwentyOne API. Endpoints are sync on purpose: FastAPI runs them in a thread pool and llm.py serializes
generation with one lock, so concurrent requests queue instead of crashing a model swap."""
from __future__ import annotations

import json
import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src import ingest, llm, rag, router
from src.settings import ConfigError, get_settings
from src.tools import file_tool, project_builder

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # one INFO line per Ollama/Chroma call is noise
log = logging.getLogger("twentyone.api")

MAX_IMAGE_BYTES = 15 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()  # fail fast on bad config
    for w in s.warnings:
        log.warning("config: %s", w)
    for d in (s.paths.workspace_dir, s.paths.log_dir):
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.warning("cannot create %s: %s (check host folder ownership, see START_HERE.md)", d, exc)
    log.info("ready: profile=%s ollama=%s embed=%s chroma=%s:%s", s.profile, s.backend.base_url,
             s.base_url_for("embed"), s.chroma_host, s.chroma_port)
    yield


app = FastAPI(title="TwentyOne AI", version="2.0", lifespan=lifespan)


@app.exception_handler(llm.LLMError)
async def _llm_error(_: Request, exc: llm.LLMError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "type": type(exc).__name__})


@app.exception_handler(ConfigError)
async def _config_error(_: Request, exc: ConfigError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(file_tool.FileToolError)
async def _file_error(_: Request, exc: file_tool.FileToolError):
    return JSONResponse(status_code=400, content={"detail": {"status": "error", "error": str(exc)}})


@app.exception_handler(project_builder.ProjectError)
async def _project_error(_: Request, exc: project_builder.ProjectError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


# ── health / models ─────────────────────────────────────────

@app.get("/health")
def health(deep: bool = False):
    if not deep:
        return {"status": "ok"}
    s = get_settings()
    checks = {}
    for name, base in (("ollama", s.backend.base_url), ("ollama_embed", s.base_url_for("embed"))):
        try:
            llm.tags(base)
            checks[name] = "ok"
        except llm.LLMError as exc:
            checks[name] = f"error: {exc}"
    try:
        rag.chroma().heartbeat()
        checks["chroma"] = "ok"
    except Exception as exc:
        checks["chroma"] = f"error: {exc}"
    return {"status": "ok" if all(v == "ok" for v in checks.values()) else "degraded", "checks": checks}


@app.get("/models")
def models():
    s = get_settings()
    pulled: dict[str, set] = {}
    loaded: dict[str, dict] = {}
    errors = {}
    for base in {s.base_url_for(r) for r in s.roles}:
        try:
            pulled[base] = llm.tags(base)
            loaded[base] = {llm.normalize_model(m.get("name", "")): m for m in llm.ps(base)}
        except llm.LLMError as exc:
            errors[base] = str(exc)
    roles = {}
    for name, rc in s.roles.items():
        base = s.base_url_for(name)
        key = llm.normalize_model(rc.model)
        info = loaded.get(base, {}).get(key)
        roles[name] = {
            "model": rc.model, "pull": rc.pull, "num_ctx": rc.num_ctx,
            "pulled": key in pulled.get(base, set()) if base in pulled else None,
            "loaded": info is not None if base in loaded else None,
            "vram_gb": round(info.get("size_vram", 0) / 1e9, 2) if info else None,
        }
    missing = [n for n, r in roles.items() if r["pulled"] is False and s.roles[n].pull == "now"]
    return {"profile": s.profile, "roles": roles, "missing_required": missing, "errors": errors,
            "warnings": s.warnings}


@app.post("/warm")
def warm(role: str = Query(...)):
    get_settings().role(role)
    r = llm.warm(role)
    return {"role": role, "model": r.model, "timings": r.timings}


# ── ask ─────────────────────────────────────────────────────

class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    role: str | None = None


def _messages(role: str, prompt: str, retrieval: rag.Retrieval) -> list[dict]:
    s = get_settings()
    system = s.prompts.system.strip()
    hint = s.prompts.role_hints.get(role)
    if hint:
        system += "\n" + hint.strip()
    msgs = [{"role": "system", "content": system}]
    if retrieval.found:
        msgs.append({"role": "system", "content": f"{s.prompts.rag_header.strip()}\n\n{retrieval.context}"})
    msgs.append({"role": "user", "content": prompt})
    return msgs


def _answer(decision: router.Decision, retrieval: rag.Retrieval, result: llm.ChatResult) -> dict:
    return {
        "answer": result.text,
        "role": result.role,
        "requested_role": decision.role,
        "model": result.model,
        "reason": decision.reason,
        "fallback_from": result.fallback_from,
        "context_found": retrieval.found,
        "sources": retrieval.hits,
        "memory_error": retrieval.error,
        "timings": result.timings,
    }


@app.post("/ask")
def ask(req: AskRequest):
    decision = router.decide(req.question, role=req.role)
    if not decision.prompt.strip():
        raise HTTPException(400, "the question is empty after removing the override prefix")
    retrieval = rag.retrieve(decision.prompt)
    result = llm.chat(decision.role, _messages(decision.role, decision.prompt, retrieval))
    return _answer(decision, retrieval, result)


@app.post("/ask-image")
async def ask_image(question: str = Form(...), image: UploadFile = File(...), role: str | None = Form(None)):
    data = await image.read()
    if not data:
        raise HTTPException(400, "image is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, f"image is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    from starlette.concurrency import run_in_threadpool

    def work():
        decision = router.decide(question, has_image=True, role=role)
        retrieval = rag.retrieve(decision.prompt)
        result = llm.chat(decision.role, _messages(decision.role, decision.prompt, retrieval), images=[data])
        return _answer(decision, retrieval, result)

    return await run_in_threadpool(work)


# ── memory ──────────────────────────────────────────────────

_ingest_state = {"running": False, "started": None, "finished": None, "report": None, "error": None}
_ingest_lock = threading.Lock()


def _run_ingest(only):
    try:
        report = ingest.run_ingest(only)
        _ingest_state.update(report=report, error=None)
    except Exception as exc:
        log.exception("ingest failed")
        _ingest_state.update(error=str(exc))
    finally:
        _ingest_state.update(running=False, finished=time.strftime("%Y-%m-%dT%H:%M:%S"))


@app.post("/ingest")
def run_ingest(background: bool = False, only: str | None = None):
    """Embed conversations, documents and coding issues into the *_v2 collections.
    ?background=true returns immediately; poll GET /ingest/status. ?only=documents,coding_issues limits sources."""
    parts = [p.strip() for p in only.split(",")] if only else None
    with _ingest_lock:
        if _ingest_state["running"]:
            raise HTTPException(409, "an ingest is already running")
        _ingest_state.update(running=True, started=time.strftime("%Y-%m-%dT%H:%M:%S"), finished=None,
                             report=None, error=None)
    if background:
        threading.Thread(target=_run_ingest, args=(parts,), daemon=True, name="ingest").start()
        return JSONResponse(status_code=202, content={"status": "started", "poll": "/ingest/status"})
    _run_ingest(parts)
    if _ingest_state["error"]:
        raise HTTPException(502, f"ingest failed: {_ingest_state['error']}")
    return {"status": "done", "chunks_added": _ingest_state["report"]}


@app.get("/ingest/status")
def ingest_status():
    return _ingest_state


@app.get("/memory/search")
def memory_search(q: str = Query(..., min_length=1), k: int = Query(5, ge=1, le=50)):
    """Show raw matches and distances so you can tune rag.max_distance with your own data."""
    s = get_settings().rag
    return {"max_distance": s.max_distance, "hits": rag.search(q, k)}


class IssueEntry(BaseModel):
    error: str = Field(min_length=1)
    cause: str = ""
    fix: str = Field(min_length=1)


def _index_issue(entry: dict) -> None:
    try:
        ingest.ingest_issue(entry)
    except Exception as exc:
        log.warning("issue saved but not indexed yet (%s); it will be picked up by the next /ingest", exc)


@app.post("/issue")
def add_issue(entry: IssueEntry, background_tasks: BackgroundTasks):
    path = get_settings().paths.issues_file
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry.model_dump(), ensure_ascii=False) + "\n")
    background_tasks.add_task(_index_issue, entry.model_dump())
    return {"status": "added", "indexing": "background"}


# ── files ───────────────────────────────────────────────────

class CreateFileRequest(BaseModel):
    path: str
    content: str = ""
    overwrite: bool = False


class CreateFolderRequest(BaseModel):
    path: str


@app.post("/create-file")
def create_file(req: CreateFileRequest):
    return file_tool.create_file(req.path, req.content, overwrite=req.overwrite)


@app.post("/create-folder")
def create_folder(req: CreateFolderRequest):
    return file_tool.create_folder(req.path)


# ── project builder ─────────────────────────────────────────

class PlanRequest(BaseModel):
    request: str = Field(min_length=1)
    project_name: str


class ApproveRequest(BaseModel):
    files: list[dict] | None = None      # replace the planned file list: [{path, purpose}]
    remove: list[str] | None = None      # or drop some planned paths
    overwrite: bool = False              # replace files that already existed in the project folder


class CreateProjectRequest(PlanRequest):
    auto_approve: bool = False


@app.post("/project/plan")
def project_plan(req: PlanRequest):
    return project_builder.plan(req.request, req.project_name)


@app.get("/project")
def project_list():
    return project_builder.list_plans()


@app.get("/project/{plan_id}")
def project_get(plan_id: str):
    return project_builder.load(plan_id)


@app.post("/project/{plan_id}/approve", status_code=202)
def project_approve(plan_id: str, req: ApproveRequest | None = None):
    req = req or ApproveRequest()
    return project_builder.approve(plan_id, files=req.files, remove=req.remove, overwrite=req.overwrite)


@app.post("/project/{plan_id}/resume", status_code=202)
def project_resume(plan_id: str, overwrite: bool = False):
    return project_builder.resume(plan_id, overwrite=overwrite)


@app.post("/create-project")
def create_project(req: CreateProjectRequest):
    """Old endpoint kept as a thin alias: plans only, unless auto_approve=true (T4.4)."""
    m = project_builder.plan(req.request, req.project_name)
    if req.auto_approve:
        m = project_builder.approve(m["plan_id"])
    return m
