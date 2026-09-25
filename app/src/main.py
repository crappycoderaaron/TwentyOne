import base64
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form
from pydantic import BaseModel

from src.models import get_embed_model, get_chat_model, get_vision_model
from src.rag import retrieve
from src.router import choose_role, build_prompt
from src.ingest import run_ingest
from src.tools.file_tool import create_file, create_folder
from src.tools.project_tool import create_project
from src.config import WORKSPACE_DIR


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("[startup] Creating workspace directory...")
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    print("[startup] Pre-loading embedrding model...")
    get_embed_model()
    print("[startup] Ready.")
    yield


app = FastAPI(title="TwentyOne AI", lifespan=lifespan)


# ── Health ──────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok"}


# ── Ask (text) ──────────────────────────────────────────────
class AskRequest(BaseModel):
    question: str

@app.post("/ask")
def ask(req: AskRequest):
    role = choose_role(req.question)
    context = retrieve(req.question)
    prompt = build_prompt(req.question, context)
    model = get_chat_model()
    result = model.create_chat_completion(
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=2048,
    )
    return {
        "answer": result["choices"][0]["message"]["content"],
        "role": role,
        "context_found": bool(context.strip()),
    }


# ── Ask (image) ─────────────────────────────────────────────
@app.post("/ask-image")
async def ask_image(question: str = Form(...), image: UploadFile = File(...)):
    image_bytes = await image.read()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")
    ext = image.filename.split(".")[-1].lower()
    mime = f"image/{ext}" if ext in ("png", "jpg", "jpeg", "webp") else "image/png"
    context = retrieve(question)
    prompt_text = build_prompt(question, context)
    model = get_vision_model()
    result = model.create_chat_completion(
        messages=[{"role": "user", "content": [
            {"type": "image_url",
             "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
            {"type": "text", "text": prompt_text},
        ]}],
        max_tokens=2048,
    )
    return {
        "answer": result["choices"][0]["message"]["content"],
        "role": "vision",
        "context_found": bool(context.strip()),
    }


# ── Ingest ──────────────────────────────────────────────────
@app.post("/ingest")
def ingest():
    return {"status": "done", "chunks_added": run_ingest()}


# ── Add coding issue ────────────────────────────────────────
class IssueEntry(BaseModel):
    error: str
    cause: str
    fix: str

@app.post("/issue")
def add_issue(entry: IssueEntry):
    issues_file = Path("/app/rag/coding_issues/log.jsonl")
    with issues_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry.dict(), ensure_ascii=False) + "\n")
    results = run_ingest()
    return {"status": "added", "chunks_added": results.get("coding_issues", 0)}


# ── Create file ─────────────────────────────────────────────
class CreateFileRequest(BaseModel):
    path: str
    content: str = ""

@app.post("/create-file")
def api_create_file(req: CreateFileRequest):
    return create_file(req.path, req.content)


# ── Create folder ───────────────────────────────────────────
class CreateFolderRequest(BaseModel):
    path: str

@app.post("/create-folder")
def api_create_folder(req: CreateFolderRequest):
    return create_folder(req.path)


# ── Create project (agentic) ────────────────────────────────
class CreateProjectRequest(BaseModel):
    request: str          # "Create a React app with routing and a login page"
    project_name: str     # "MyApp"

@app.post("/create-project")
def api_create_project(req: CreateProjectRequest):
    """
    The AI plans the full project structure and creates every file/folder.
    Returns a step-by-step log of what was created.
    Files appear in workspace/<project_name>/ on your host machine.
    In Rider: look in the workspace/ folder in Project Explorer.
    """
    return create_project(req.request, req.project_name)