"""Ingestion into the *_v2 Chroma collections (T3.1).

- ids are content hashes of (source, chunk), so re-running never duplicates and never overwrites a different chunk (F7)
- every chunk gets its own record; long unbroken tokens are hard-split instead of truncated (F8)
- documents are embedded with the nomic `search_document:` prefix, in batches (F9)
- with rag.prune_stale, chunks whose source text changed or disappeared are removed on a full run
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from src import llm, rag
from src.settings import get_settings

log = logging.getLogger("twentyone.ingest")

DOC_SUFFIXES = {".txt", ".md", ".pdf"}


@dataclass
class Item:
    source: str                       # stable key, e.g. "doc:notes/setup.md" or "coding_issues_log"
    text: str
    meta: dict = field(default_factory=dict)


def chunk_text(text: str, words: int, overlap: int, max_chars: int) -> list[str]:
    """Split into overlapping word windows capped by both word count and characters. Never drops text."""
    tokens: list[str] = []
    for tok in text.split():
        if len(tok) > max_chars:
            tokens.extend(tok[i:i + max_chars] for i in range(0, len(tok), max_chars))
        else:
            tokens.append(tok)
    chunks: list[str] = []
    i, n = 0, len(tokens)
    while i < n:
        j, length = i, 0
        while j < n and (j - i) < words:
            add = len(tokens[j]) + (1 if j > i else 0)
            if j > i and length + add > max_chars:
                break
            length += add
            j += 1
        chunks.append(" ".join(tokens[i:j]))
        if j >= n:
            break
        # overlap never exceeds half the window, so short (char-capped) windows still advance quickly
        i = j - min(overlap, (j - i) // 2)
    return chunks


def chunk_id(source: str, chunk: str) -> str:
    return hashlib.sha256(f"{source}\x00{chunk}".encode("utf-8")).hexdigest()[:32]


def _batched(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def ingest_items(kind: str, items: list[Item], *, prune: bool = False) -> dict:
    s = get_settings()
    cfg = s.rag
    col = rag.collection(kind)
    records: dict[str, tuple[str, dict]] = {}
    per_source: dict[str, set[str]] = {}
    for item in items:
        per_source.setdefault(item.source, set())
        for chunk in chunk_text(item.text, cfg.chunk_words, cfg.chunk_overlap, cfg.max_chunk_chars):
            cid = chunk_id(item.source, chunk)
            per_source[item.source].add(cid)
            meta = {"source": item.source, "kind": kind}
            meta.update({k: v for k, v in item.meta.items() if isinstance(v, (str, int, float, bool))})
            records[cid] = (chunk, meta)

    ids = list(records)
    existing: set[str] = set()
    for batch in _batched(ids, 500):
        existing.update(col.get(ids=batch, include=[])["ids"])
    new_ids = [i for i in ids if i not in existing]

    batch_size = s.role("embed").batch_size
    for batch in _batched(new_ids, batch_size):
        texts = [records[i][0] for i in batch]
        vectors = llm.embed(texts, "document")
        col.upsert(ids=batch, documents=texts, metadatas=[records[i][1] for i in batch], embeddings=vectors)

    pruned = 0
    if prune:
        for source, keep in per_source.items():
            have = col.get(where={"source": source}, include=[])["ids"]
            stale = [i for i in have if i not in keep]
            for batch in _batched(stale, 500):
                col.delete(ids=batch)
            pruned += len(stale)
    log.info("%s: %d new, %d unchanged, %d pruned", kind, len(new_ids), len(existing), pruned)
    return {"new": len(new_ids), "unchanged": len(existing), "pruned": pruned}


def issue_text(entry: dict) -> str:
    return f"Error: {entry.get('error', '')}\nCause: {entry.get('cause', '')}\nFix: {entry.get('fix', '')}"


def load_conversations(path: Path) -> list[Item]:
    if not path.is_file():
        return []
    pairs = json.loads(path.read_text(encoding="utf-8"))
    return [Item(source="conversations", text=f"Q: {p['user']}\nA: {p['assistant']}")
            for p in pairs if p.get("user") and p.get("assistant")]


def _read_document(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    return path.read_text(encoding="utf-8", errors="ignore")


def load_documents(root: Path) -> list[Item]:
    if not root.is_dir():
        return []
    items = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in DOC_SUFFIXES:
            try:
                rel = path.relative_to(root).as_posix()
                items.append(Item(source=f"doc:{rel}", text=_read_document(path), meta={"file": rel}))
            except Exception as exc:
                log.warning("skipping %s: %s", path, exc)
    return items


def load_issues(path: Path) -> tuple[list[Item], list[int]]:
    """Return items plus the 1-based line numbers that were not valid JSON."""
    if not path.is_file():
        return [], []
    items, bad = [], []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            items.append(Item(source="coding_issues_log", text=issue_text(json.loads(line))))
        except (json.JSONDecodeError, AttributeError):
            bad.append(n)
    return items, bad


def run_ingest(only: list[str] | None = None) -> dict:
    s = get_settings()
    prune = s.rag.prune_stale
    report: dict = {}
    if not only or "conversations" in only:
        report["conversations"] = ingest_items(
            "conversations", load_conversations(s.paths.cleaned_dir / "cleaned_conversations.json"), prune=prune)
    if not only or "documents" in only:
        report["documents"] = ingest_items("documents", load_documents(s.paths.documents_dir), prune=prune)
    if not only or "coding_issues" in only:
        items, bad = load_issues(s.paths.issues_file)
        report["coding_issues"] = ingest_items("coding_issues", items, prune=prune)
        if bad:
            report["coding_issues"]["invalid_lines"] = bad
    return report


def ingest_issue(entry: dict) -> dict:
    """Index one new coding issue only (T3.4) - no full re-ingest, no pruning."""
    return ingest_items("coding_issues", [Item(source="coding_issues_log", text=issue_text(entry))], prune=False)
