import json

from src import ingest, rag
from src.settings import get_settings


def _words(chunks):
    return [w for c in chunks for w in c.split()]


def test_chunks_cover_every_word_in_order():
    text = " ".join(f"w{i}" for i in range(1000))
    chunks = ingest.chunk_text(text, words=120, overlap=20, max_chars=1500)
    seen = []
    for c in chunks:
        for w in c.split():
            if not seen or int(w[1:]) > int(seen[-1][1:]):
                seen.append(w)
    assert seen == text.split()
    assert all(len(c.split()) <= 120 for c in chunks)


def test_long_unbroken_token_is_split_not_truncated():
    blob = "x" * 5000
    chunks = ingest.chunk_text(f"start {blob} end", words=120, overlap=20, max_chars=1500)
    assert all(len(c) <= 1500 for c in chunks)
    assert "".join(_words(chunks)).count("x") >= 5000          # nothing lost
    assert chunks[0].startswith("start") and chunks[-1].endswith("end")


def test_char_capped_windows_still_advance():
    text = " ".join("y" * 100 for _ in range(300))           # 15 tokens fit in 1500 chars
    chunks = ingest.chunk_text(text, words=120, overlap=20, max_chars=1500)
    assert len(chunks) < 60                                    # was ~300 with a naive overlap


def test_empty_text_gives_no_chunks():
    assert ingest.chunk_text("   \n ", 120, 20, 1500) == []


def test_ids_are_content_hashes():
    a = ingest.chunk_id("doc:a.md", "same text")
    assert a == ingest.chunk_id("doc:a.md", "same text")
    assert a != ingest.chunk_id("doc:b.md", "same text")
    assert a != ingest.chunk_id("doc:a.md", "other text")


def test_every_chunk_gets_its_own_record(fake_ollama, fake_chroma):
    long_doc = " ".join(f"word{i}" for i in range(400))
    r = ingest.ingest_items("documents", [ingest.Item(source="doc:long.md", text=long_doc)])
    col = rag.collection("documents")
    assert r["new"] == col.count() > 1                          # F7: no overwrite under one id
    assert all(m["metadata"]["source"] == "doc:long.md" for m in col.rows.values())


def test_reingest_is_idempotent_and_prunes_changed_sources(fake_ollama, fake_chroma):
    items = [ingest.Item(source="doc:a.md", text="alpha beta gamma"),
             ingest.Item(source="doc:b.md", text="delta epsilon")]
    assert ingest.ingest_items("documents", items, prune=True)["new"] == 2
    again = ingest.ingest_items("documents", items, prune=True)
    assert again == {"new": 0, "unchanged": 2, "pruned": 0}
    items[0] = ingest.Item(source="doc:a.md", text="alpha beta CHANGED")
    changed = ingest.ingest_items("documents", items, prune=True)
    assert changed == {"new": 1, "unchanged": 1, "pruned": 1}
    assert rag.collection("documents").count() == 2


def test_documents_use_document_prefix(fake_ollama, fake_chroma):
    ingest.ingest_items("documents", [ingest.Item(source="doc:a.md", text="hello")])
    body = [b for _, p, b in fake_ollama.calls if p == "/api/embed"][-1]
    assert body["input"] == ["search_document: hello"]


def test_run_ingest_reads_all_sources(fake_ollama, fake_chroma):
    s = get_settings()
    s.paths.cleaned_dir.mkdir(parents=True)
    (s.paths.cleaned_dir / "cleaned_conversations.json").write_text(json.dumps(
        [{"user": "how do I fix module not found", "assistant": "run npm install"}]))
    s.paths.documents_dir.mkdir(parents=True)
    (s.paths.documents_dir / "notes.md").write_text("docker compose tips")
    (s.paths.documents_dir / "sub").mkdir()
    (s.paths.documents_dir / "sub" / "deep.txt").write_text("nested note")
    (s.paths.documents_dir / "image.png").write_bytes(b"\x89PNG")
    s.paths.issues_file.parent.mkdir(parents=True)
    s.paths.issues_file.write_text(
        '{"error": "CORS blocked", "cause": "no middleware", "fix": "app.use(cors())"}\nnot json\n')
    report = ingest.run_ingest()
    assert report["conversations"]["new"] == 1
    assert report["documents"]["new"] == 2
    assert report["coding_issues"]["new"] == 1 and report["coding_issues"]["invalid_lines"] == [2]
    sources = {r["metadata"]["source"] for r in rag.collection("documents").rows.values()}
    assert sources == {"doc:notes.md", "doc:sub/deep.txt"}


def test_ingest_issue_adds_one_entry_without_pruning(fake_ollama, fake_chroma):
    s = get_settings()
    s.paths.issues_file.parent.mkdir(parents=True)
    s.paths.issues_file.write_text('{"error": "e1", "cause": "c1", "fix": "f1"}\n')
    ingest.run_ingest(["coding_issues"])
    r = ingest.ingest_issue({"error": "e2", "cause": "c2", "fix": "f2"})
    assert r == {"new": 1, "unchanged": 0, "pruned": 0}
    assert rag.collection("coding_issues").count() == 2


def test_retrieve_filters_weak_matches_and_uses_query_prefix(fake_ollama, fake_chroma):
    ingest.ingest_items("coding_issues", [
        ingest.Item(source="coding_issues_log", text="Error: module not found express\nFix: npm install"),
        ingest.Item(source="coding_issues_log", text="Error: kubernetes pod pending\nFix: add node")])
    r = rag.retrieve("module not found express")
    assert r.found and "npm install" in r.context and "kubernetes" not in r.context
    assert r.hits[0]["kind"] == "coding_issues"
    assert fake_ollama.calls[-1][2]["input"] == ["search_query: module not found express"]
    assert not rag.retrieve("completely unrelated banana smoothie").found


def test_retrieve_survives_chroma_outage(fake_ollama):
    class Down:
        def get_or_create_collection(self, **_):
            raise ConnectionError("chroma down")
    rag.reset_client(Down())
    r = rag.retrieve("anything")
    assert not r.found and "chroma down" in r.error
