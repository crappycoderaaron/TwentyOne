"""Every test gets its own temp workspace/logs and a fresh settings load from the real config/ files."""
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()


def _config_dir() -> Path:
    for candidate in (Path("/app/config"), HERE.parents[2] / "config", HERE.parents[1] / "config"):
        if (candidate / "models.yaml").is_file():
            return candidate
    raise RuntimeError("config/ not found (mount it at /app/config)")


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIG_DIR", str(_config_dir()))
    monkeypatch.delenv("TWENTYONE_PROFILE", raising=False)
    for name, sub in (("WORKSPACE_DIR", "workspace"), ("LOG_DIR", "logs"), ("DATA_DIR", "data"),
                      ("CLEANED_DIR", "cleaned"), ("DOCUMENTS_DIR", "documents")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("ISSUES_FILE", str(tmp_path / "coding_issues" / "log.jsonl"))
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.test")
    monkeypatch.setenv("OLLAMA_EMBED_URL", "http://embed.test")
    from src import llm, rag, settings
    settings.reload_settings()
    yield tmp_path
    llm.set_transport(None)
    rag.reset_client(None)
    settings.get_settings.cache_clear()


@pytest.fixture
def fake_ollama():
    from src import llm
    from tests.fakes import FakeOllama
    fake = FakeOllama()
    llm.set_transport(fake.transport())
    return fake


@pytest.fixture
def fake_chroma():
    from src import rag
    from tests.fakes import FakeChroma
    fake = FakeChroma()
    rag.reset_client(fake)
    return fake
