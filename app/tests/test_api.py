import json
import time

import pytest
from fastapi.testclient import TestClient

from src.settings import get_settings


@pytest.fixture
def client(fake_ollama, fake_chroma):
    from src.main import app
    s = get_settings()
    fake_ollama.add_models(*(s.role(r).model for r in ("light", "coder", "router", "vision")))
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    deep = client.get("/health", params={"deep": True}).json()
    assert deep["status"] == "ok" and set(deep["checks"]) == {"ollama", "ollama_embed", "chroma"}


def test_ask_routes_and_reports(client, fake_ollama):
    r = client.post("/ask", json={"question": "/code write fizzbuzz"}).json()
    s = get_settings()
    assert r["role"] == "coder" and r["model"] == s.role("coder").model
    assert r["reason"] == "override /code" and r["timings"]["tokens_per_s"] == 25.0
    body = fake_ollama.chat_calls()[-1]
    assert body["messages"][-1] == {"role": "user", "content": "write fizzbuzz"}
    assert "senior software engineer" in body["messages"][0]["content"]          # role hint from prompts.yaml


def test_ask_uses_memory_when_relevant(client, fake_ollama):
    client.post("/issue", json={"error": "module not found express", "cause": "fresh clone", "fix": "npm install"})
    r = client.post("/ask", json={"question": "how do I fix a module not found error with express"}).json()
    assert r["context_found"] is True and r["sources"][0]["kind"] == "coding_issues"
    system_msgs = [m["content"] for m in fake_ollama.chat_calls()[-1]["messages"] if m["role"] == "system"]
    assert any("npm install" in m for m in system_msgs)


def test_memory_search_shows_distances(client):
    client.post("/issue", json={"error": "module not found express", "fix": "npm install"})
    hits = client.get("/memory/search", params={"q": "module not found express"}).json()["hits"]
    assert hits and hits[0]["kept"] is True and "distance" in hits[0]


def test_ask_role_field_and_fallback(client, fake_ollama):
    r = client.post("/ask", json={"question": "hi", "role": "reasoner"}).json()
    assert r["requested_role"] == "reasoner" and r["fallback_from"] == "reasoner"   # reasoner not pulled
    assert r["role"] == "coder"


def test_ask_unknown_role_is_400(client):
    assert client.post("/ask", json={"question": "hi", "role": "ghost"}).status_code == 400


def test_missing_model_is_503_not_a_crash(client, fake_ollama):
    fake_ollama.models["http://ollama.test"].clear()
    r = client.post("/ask", json={"question": "who is superman"})
    assert r.status_code == 503 and "pull-models" in r.json()["detail"]


def test_ask_image(client, fake_ollama):
    r = client.post("/ask-image", data={"question": "what is this"}, files={"image": ("s.png", b"\x89PNG", "image/png")})
    assert r.status_code == 200 and r.json()["role"] == "vision"
    assert fake_ollama.chat_calls()[-1]["messages"][-1]["images"]


def test_issue_appends_and_indexes_in_background(client):
    r = client.post("/issue", json={"error": "CORS blocked", "cause": "no middleware", "fix": "app.use(cors())"})
    assert r.json() == {"status": "added", "indexing": "background"}
    line = get_settings().paths.issues_file.read_text().splitlines()[-1]
    assert json.loads(line)["fix"] == "app.use(cors())"


def test_ingest_sync_and_background(client):
    r = client.post("/ingest", params={"only": "coding_issues"})
    assert r.status_code == 200 and r.json()["status"] == "done"
    r = client.post("/ingest", params={"background": True})
    assert r.status_code == 202
    for _ in range(50):
        st = client.get("/ingest/status").json()
        if not st["running"]:
            break
        time.sleep(0.05)
    assert st["error"] is None and "documents" in st["report"]


def test_create_file_escape_is_400_with_error(client):
    r = client.post("/create-file", json={"path": "../escape.txt", "content": "x"})
    assert r.status_code == 400 and r.json()["detail"]["status"] == "error"
    assert client.post("/create-file", json={"path": "ok.txt", "content": "x"}).json()["status"] == "ok"
    assert client.post("/create-file", json={"path": "ok.txt", "content": "y"}).status_code == 400
    assert client.post("/create-folder", json={"path": "dir/sub"}).json()["status"] == "ok"


def test_models_endpoint(client):
    m = client.get("/models").json()
    assert m["roles"]["light"]["pulled"] is True and m["roles"]["reasoner"]["pulled"] is False
    assert m["missing_required"] == []
    assert m["roles"]["embed"]["pulled"] is True


def test_warm(client):
    r = client.post("/warm", params={"role": "light"}).json()
    assert r["role"] == "light" and r["timings"]["load_s"] == 2.0


def test_project_flow(client, fake_ollama):
    fake_ollama.replies.extend([
        {"summary": "hello", "files": [{"path": "hello.py", "purpose": "prints"}]},
        {"content": "print('hi')\n"}])
    plan = client.post("/project/plan", json={"request": "hello world python script", "project_name": "vtest"}).json()
    pid = plan["plan_id"]
    assert client.get("/project").json()[0]["plan_id"] == pid
    r = client.post(f"/project/{pid}/approve", json={})
    assert r.status_code == 202
    for _ in range(100):
        m = client.get(f"/project/{pid}").json()
        if m["status"] in ("done", "partial", "failed"):
            break
        time.sleep(0.05)
    assert m["status"] == "done"
    assert client.post(f"/project/{pid}/approve", json={}).status_code == 409
    assert client.get("/project/0123456789ab").status_code == 404


def test_create_project_alias_plans_only_by_default(client, fake_ollama):
    fake_ollama.replies.append({"summary": "s", "files": [{"path": "a.py", "purpose": "p"}]})
    m = client.post("/create-project", json={"request": "x", "project_name": "alias"}).json()
    assert m["status"] == "planned"
