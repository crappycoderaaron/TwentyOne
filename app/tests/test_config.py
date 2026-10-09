import importlib
from pathlib import Path

import pytest

import src.config as config


@pytest.fixture
def reload_config(monkeypatch):
    yield lambda: importlib.reload(config)
    monkeypatch.undo()
    importlib.reload(config)


def test_defaults(monkeypatch, reload_config):
    for var in ("CHAT_MODEL", "CHAT_GPU_LAYERS", "CHAT_CTX", "CHROMA_HOST",
                "CHROMA_PORT", "WORKSPACE_DIR"):
        monkeypatch.delenv(var, raising=False)
    cfg = reload_config()
    assert cfg.CHAT_MODEL == Path("/models/Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf")
    assert cfg.CHAT_GPU_LAYERS == 35
    assert cfg.CHAT_CTX == 8192
    assert cfg.CHROMA_HOST == "chromadb"
    assert cfg.CHROMA_PORT == 8000
    assert cfg.WORKSPACE_DIR == Path("/app/workspace")


def test_env_overrides(monkeypatch, reload_config):
    monkeypatch.setenv("CHAT_MODEL", "other.gguf")
    monkeypatch.setenv("CHAT_GPU_LAYERS", "0")
    monkeypatch.setenv("CHROMA_PORT", "9000")
    monkeypatch.setenv("WORKSPACE_DIR", "/tmp/ws")
    cfg = reload_config()
    assert cfg.CHAT_MODEL == Path("/models/other.gguf")
    assert cfg.CHAT_GPU_LAYERS == 0
    assert cfg.CHROMA_PORT == 9000
    assert cfg.WORKSPACE_DIR == Path("/tmp/ws")


def test_non_integer_env_fails_fast(monkeypatch, reload_config):
    monkeypatch.setenv("CHAT_CTX", "big")
    with pytest.raises(ValueError):
        reload_config()
