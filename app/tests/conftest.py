import sys
import types
from unittest.mock import MagicMock

import pytest

# Stub the heavy native deps before any src module is imported, so tests
# never need a GPU, model files or a Chroma server.
llama_cpp = types.ModuleType("llama_cpp")
llama_cpp.Llama = MagicMock(name="Llama")
sys.modules.setdefault("llama_cpp", llama_cpp)

chromadb = types.ModuleType("chromadb")
chromadb.HttpClient = MagicMock(name="HttpClient")
sys.modules.setdefault("chromadb", chromadb)


class FakeCollection:
    """In-memory stand-in for a Chroma collection."""

    def __init__(self, query_docs=None):
        self.store = {}
        self.upserts = []
        self.query_docs = query_docs or []

    def get(self):
        return {"ids": list(self.store)}

    def upsert(self, ids, documents, metadatas, embeddings):
        self.upserts.append(ids[0])
        self.store[ids[0]] = {"document": documents[0], "metadata": metadatas[0],
                              "embedding": embeddings[0]}

    def query(self, query_embeddings, n_results):
        return {"documents": [self.query_docs[:n_results]]}


class FakeChroma:
    """In-memory stand-in for chromadb.HttpClient."""

    def __init__(self):
        self.collections = {}

    def get_or_create_collection(self, name):
        return self.collections.setdefault(name, FakeCollection())

    def get_collection(self, name):
        if name not in self.collections:
            raise ValueError(f"Collection {name} does not exist")
        return self.collections[name]


class FakeModel:
    """Stand-in for a llama_cpp.Llama chat model."""

    def __init__(self, content="fake answer"):
        self.content = content
        self.calls = []

    def create_chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        return {"choices": [{"message": {"content": self.content}}]}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    ws = tmp_path / "workspace"
    ws.mkdir()
    monkeypatch.setattr("src.tools.file_tool.WORKSPACE_DIR", ws)
    return ws


@pytest.fixture
def fake_chroma():
    return FakeChroma()
