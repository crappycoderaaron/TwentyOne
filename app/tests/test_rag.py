from unittest.mock import MagicMock

import pytest

import src.rag as rag
from conftest import FakeChroma, FakeCollection


@pytest.mark.parametrize("raw, expected", [
    ([0.1, 0.2, 0.3], [0.1, 0.2, 0.3]),        # flat vector
    ([[0.1, 0.2, 0.3]], [0.1, 0.2, 0.3]),      # batched (one row)
])
def test_embed_text_unwraps_batched_result(monkeypatch, raw, expected):
    model = MagicMock()
    model.embed.return_value = raw
    monkeypatch.setattr(rag, "get_embed_model", lambda: model)
    assert rag.embed_text("hello") == expected
    model.embed.assert_called_once_with("hello")


def test_get_chroma_is_a_singleton(monkeypatch):
    client_cls = MagicMock(name="HttpClient")
    monkeypatch.setattr(rag.chromadb, "HttpClient", client_cls)
    monkeypatch.setattr(rag, "_chroma_client", None)
    first = rag.get_chroma()
    assert rag.get_chroma() is first
    client_cls.assert_called_once_with(host=rag.CHROMA_HOST, port=rag.CHROMA_PORT)


@pytest.fixture
def chroma(monkeypatch):
    client = FakeChroma()
    monkeypatch.setattr(rag, "get_chroma", lambda: client)
    monkeypatch.setattr(rag, "embed_text", lambda text: [0.0])
    return client


def test_retrieve_formats_sections_in_order(chroma):
    chroma.collections["coding_issues"] = FakeCollection(["issue A"])
    chroma.collections["conversations"] = FakeCollection(["conv A", "conv B"])
    out = rag.retrieve("q")
    assert out == ("[Past Conversations]\nconv A\n---\nconv B"
                   "\n\n[Coding Issues]\nissue A")


def test_retrieve_caps_results_at_top_k(chroma):
    chroma.collections["documents"] = FakeCollection([f"d{i}" for i in range(10)])
    out = rag.retrieve("q")
    assert out.count("\n---\n") == rag.TOP_K - 1


def test_retrieve_with_no_collections_returns_empty(chroma):
    assert rag.retrieve("q") == ""


def test_retrieve_skips_empty_and_failing_collections(chroma):
    broken = FakeCollection()
    broken.query = MagicMock(side_effect=RuntimeError("chroma down"))
    chroma.collections["conversations"] = broken
    chroma.collections["documents"] = FakeCollection([])
    chroma.collections["coding_issues"] = FakeCollection(["issue A"])
    assert rag.retrieve("q") == "[Coding Issues]\nissue A"
