import json

import pytest

import src.ingest as ingest
from conftest import FakeCollection
from src.ingest import CHUNK_OVERLAP, CHUNK_WORDS, chunk_text, process_source, robust_embed


def words(n, prefix="w"):
    return " ".join(f"{prefix}{i}" for i in range(n))


# ── chunk_text ──────────────────────────────────────────────

@pytest.mark.parametrize("text, expected", [
    ("", []),
    ("   \n ", []),
    ("short text", ["short text"]),
])
def test_chunk_text_small_inputs(text, expected):
    assert chunk_text(text) == expected


def test_chunk_text_exactly_chunk_size_is_one_chunk():
    text = words(CHUNK_WORDS)
    assert chunk_text(text) == [text]


def test_chunk_text_overlaps_and_covers_every_word():
    text = words(250)
    chunks = chunk_text(text)
    step = CHUNK_WORDS - CHUNK_OVERLAP
    assert len(chunks) == 4                     # starts at 0, 80, 160, 240
    assert all(len(c.split()) <= CHUNK_WORDS for c in chunks)
    for a, b in zip(chunks, chunks[1:]):
        assert a.split()[step:] == b.split()[:CHUNK_OVERLAP]
    covered = {w for c in chunks for w in c.split()}
    assert covered == set(text.split())


# ── robust_embed ────────────────────────────────────────────

def failing_over(limit):
    """embed_text stand-in that fails for text longer than `limit` chars."""
    def embed(text):
        if len(text) > limit:
            raise RuntimeError("context overflow")
        return [float(len(text))]
    return embed


def test_robust_embed_happy_path(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", lambda t: [1.0])
    assert robust_embed("  hello world  ") == [("hello world", [1.0])]


def test_robust_embed_blank_returns_nothing(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", lambda t: pytest.fail("should not embed"))
    assert robust_embed("   ") == []


def test_robust_embed_splits_on_failure_at_whitespace(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", failing_over(60))
    text = words(30)                            # ~170 chars
    pieces = robust_embed(text)
    assert len(pieces) > 1
    assert all(len(p) <= 60 for p, _ in pieces)
    assert " ".join(p.strip() for p, _ in pieces).split() == text.split()


def test_robust_embed_gives_up_on_short_unembeddable_text(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", failing_over(0))
    assert robust_embed("x" * ingest.MIN_CHARS) == []


def test_robust_embed_splits_text_without_spaces_in_half(monkeypatch):
    # e.g. a long base64 blob or minified line in a document
    monkeypatch.setattr(ingest, "embed_text", failing_over(60))
    text = "a" * 2500 + "b" * 2500
    pieces = robust_embed(text)
    assert "".join(p for p, _ in pieces) == text
    assert len(pieces) <= 2 ** 7                # halving, not one char at a time


# ── process_source ──────────────────────────────────────────

def test_process_source_adds_chunks_with_metadata(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", lambda t: [0.5])
    col = FakeCollection()
    saved = process_source([({"source": "a"}, "one"), ({"source": "b"}, "two")],
                           "doc", col, "Docs")
    assert saved == 2
    assert col.store == {
        "doc-0": {"document": "one", "metadata": {"source": "a"}, "embedding": [0.5]},
        "doc-1": {"document": "two", "metadata": {"source": "b"}, "embedding": [0.5]},
    }


def test_process_source_skips_existing_ids(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", lambda t: [0.5])
    col = FakeCollection()
    items = [({"source": "a"}, "one"), ({"source": "b"}, "two")]
    process_source(items, "doc", col, "Docs")
    assert process_source(items, "doc", col, "Docs") == 0
    assert col.upserts == ["doc-0", "doc-1"]


def test_process_source_keeps_every_piece_of_a_split_chunk(monkeypatch):
    monkeypatch.setattr(ingest, "embed_text", failing_over(60))
    col = FakeCollection()
    saved = process_source([({"source": "a"}, words(30))], "doc", col, "Docs")
    # the returned count should match what is actually stored
    assert saved == len(col.store)


# ── run_ingest ──────────────────────────────────────────────

@pytest.fixture
def sources(tmp_path, monkeypatch, fake_chroma):
    monkeypatch.setattr(ingest, "CONVERSATIONS_FILE", tmp_path / "cleaned_conversations.json")
    monkeypatch.setattr(ingest, "DOCUMENTS_DIR", tmp_path / "documents")
    monkeypatch.setattr(ingest, "ISSUES_FILE", tmp_path / "log.jsonl")
    monkeypatch.setattr(ingest, "get_chroma", lambda: fake_chroma)
    monkeypatch.setattr(ingest, "embed_text", lambda t: [0.0])
    return tmp_path


def test_run_ingest_with_no_sources(sources, fake_chroma):
    assert ingest.run_ingest() == {"conversations": 0, "documents": 0, "coding_issues": 0}


def test_run_ingest_reads_all_sources(sources, fake_chroma):
    (sources / "cleaned_conversations.json").write_text(json.dumps([
        {"user": "hi", "assistant": "hello"},
        {"user": "bye", "assistant": "ciao"},
    ]))
    docs = sources / "documents"
    docs.mkdir()
    (docs / "notes.md").write_text("markdown notes")
    (docs / "readme.TXT").write_text("text notes")
    (docs / "image.png").write_bytes(b"\x89PNG")
    (sources / "log.jsonl").write_text(
        json.dumps({"error": "E", "cause": "C", "fix": "F"}) + "\n"
        "\n"
        "not json\n"
    )

    assert ingest.run_ingest() == {"conversations": 2, "documents": 2, "coding_issues": 1}

    conv = fake_chroma.collections["conversations"].store
    assert conv["conv-0"]["document"] == "Q: hi\nA: hello"
    assert conv["conv-1"]["metadata"] == {"source": "conversation_history", "pair_index": 1}

    doc_sources = {v["metadata"]["source"] for v in fake_chroma.collections["documents"].store.values()}
    assert doc_sources == {"notes.md", "readme.TXT"}

    issue = fake_chroma.collections["coding_issues"].store["issue-0"]
    assert issue["document"] == "Error: E\nCause: C\nFix: F"


def test_run_ingest_is_incremental(sources, fake_chroma):
    log = sources / "log.jsonl"
    log.write_text(json.dumps({"error": "E1", "cause": "C", "fix": "F"}) + "\n")
    assert ingest.run_ingest()["coding_issues"] == 1
    with log.open("a") as f:
        f.write(json.dumps({"error": "E2", "cause": "C", "fix": "F"}) + "\n")
    assert ingest.run_ingest()["coding_issues"] == 1
    assert len(fake_chroma.collections["coding_issues"].store) == 2


def test_run_ingest_picks_up_new_document_added_before_existing_ones(sources, fake_chroma):
    docs = sources / "documents"
    docs.mkdir()
    (docs / "b.md").write_text("bravo")
    ingest.run_ingest()
    (docs / "a.md").write_text("alpha")
    ingest.run_ingest()
    stored = {v["document"] for v in fake_chroma.collections["documents"].store.values()}
    assert stored == {"alpha", "bravo"}
