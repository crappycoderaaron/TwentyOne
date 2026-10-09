import base64
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.main as main
from conftest import FakeModel


@pytest.fixture
def client(monkeypatch, workspace):
    monkeypatch.setattr(main, "WORKSPACE_DIR", workspace)
    monkeypatch.setattr(main, "retrieve", lambda q: "")
    monkeypatch.setattr(main, "run_ingest", lambda: {"coding_issues": 0})
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def chat(monkeypatch):
    model = FakeModel("chat answer")
    monkeypatch.setattr(main, "get_chat_model", lambda: model)
    return model


@pytest.fixture
def vision(monkeypatch):
    model = FakeModel("vision answer")
    monkeypatch.setattr(main, "get_vision_model", lambda: model)
    return model


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_startup_creates_workspace(monkeypatch, tmp_path):
    ws = tmp_path / "new_ws"
    monkeypatch.setattr(main, "WORKSPACE_DIR", ws)
    with TestClient(main.app):
        assert ws.is_dir()


# ── /ask ────────────────────────────────────────────────────

def test_ask_without_context(client, chat):
    r = client.post("/ask", json={"question": "what is python"})
    assert r.status_code == 200
    assert r.json() == {"answer": "chat answer", "role": "coder_light", "context_found": False}
    assert chat.calls[0]["messages"] == [
        {"role": "user", "content": "Question: what is python\nAnswer:"}]


def test_ask_with_context_and_heavy_role(client, chat, monkeypatch):
    monkeypatch.setattr(main, "retrieve", lambda q: "[Documents]\nsome memory")
    r = client.post("/ask", json={"question": "explain in detail decorators"})
    body = r.json()
    assert body["role"] == "coder_heavy"
    assert body["context_found"] is True
    assert "some memory" in chat.calls[0]["messages"][0]["content"]


def test_ask_requires_question(client, chat):
    assert client.post("/ask", json={}).status_code == 422


# ── /ask-image ──────────────────────────────────────────────

def image_url_of(model):
    content = model.calls[0]["messages"][0]["content"]
    return next(p["image_url"]["url"] for p in content if p["type"] == "image_url")


@pytest.mark.parametrize("filename, mime", [
    ("shot.png", "image/png"),
    ("shot.PNG", "image/png"),
    ("shot.webp", "image/webp"),
    ("shot.jpg", "image/jpeg"),
    ("shot.jpeg", "image/jpeg"),
    ("shot.bmp", "image/png"),
])
def test_ask_image_encodes_upload_as_data_url(client, vision, filename, mime):
    data = b"\x89PNG fake bytes"
    r = client.post("/ask-image", data={"question": "what is this"},
                    files={"image": (filename, data)})
    assert r.status_code == 200
    assert r.json() == {"answer": "vision answer", "role": "vision", "context_found": False}
    assert image_url_of(vision) == f"data:{mime};base64,{base64.b64encode(data).decode()}"


def test_ask_image_requires_both_fields(client, vision):
    assert client.post("/ask-image", data={"question": "q"}).status_code == 422
    assert client.post("/ask-image", files={"image": ("a.png", b"x")}).status_code == 422


# ── /ingest and /issue ──────────────────────────────────────

def test_ingest(client, monkeypatch):
    counts = {"conversations": 1, "documents": 2, "coding_issues": 3}
    monkeypatch.setattr(main, "run_ingest", lambda: counts)
    assert client.post("/ingest").json() == {"status": "done", "chunks_added": counts}


@pytest.fixture
def issues_file(monkeypatch, tmp_path):
    # /issue hard-codes its path; redirect that one Path() call to tmp.
    log = tmp_path / "log.jsonl"
    real_path = Path
    monkeypatch.setattr(main, "Path", lambda p: log if p == "/app/rag/coding_issues/log.jsonl"
                        else real_path(p))
    return log


def test_issue_appends_jsonl_and_reingests(client, monkeypatch, issues_file):
    monkeypatch.setattr(main, "run_ingest", lambda: {"coding_issues": 1})
    entry = {"error": "ModuleNotFoundError: x", "cause": "not installed", "fix": "pip install x"}
    r = client.post("/issue", json=entry)
    assert r.json() == {"status": "added", "chunks_added": 1}
    client.post("/issue", json={**entry, "error": "é"})
    lines = issues_file.read_text(encoding="utf-8").splitlines()
    assert [json.loads(l) for l in lines] == [entry, {**entry, "error": "é"}]


def test_issue_requires_all_fields(client, issues_file):
    assert client.post("/issue", json={"error": "x"}).status_code == 422
    assert not issues_file.exists()


# ── file endpoints ──────────────────────────────────────────

def test_create_file_endpoint(client, workspace):
    r = client.post("/create-file", json={"path": "a/b.txt", "content": "hi"})
    assert r.json()["status"] == "ok"
    assert (workspace / "a/b.txt").read_text() == "hi"


def test_create_folder_endpoint(client, workspace):
    assert client.post("/create-folder", json={"path": "x/y"}).json()["status"] == "ok"
    assert (workspace / "x/y").is_dir()


@pytest.mark.parametrize("endpoint, body", [
    ("/create-file", {"path": "../evil.txt", "content": "x"}),
    ("/create-folder", {"path": "/etc/evil"}),
])
def test_file_endpoints_reject_escape(client, endpoint, body):
    r = client.post(endpoint, json=body)
    assert r.status_code == 200
    assert r.json()["status"] == "error"


def test_create_project_endpoint(client, monkeypatch):
    seen = {}
    def fake_create_project(request, project_name):
        seen.update(request=request, project_name=project_name)
        return {"status": "done"}
    monkeypatch.setattr(main, "create_project", fake_create_project)
    r = client.post("/create-project", json={"request": "a todo app", "project_name": "Todo"})
    assert r.json() == {"status": "done"}
    assert seen == {"request": "a todo app", "project_name": "Todo"}
