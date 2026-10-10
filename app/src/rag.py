"""Retrieval from ChromaDB. Query embeddings use the nomic `search_query:` prefix (F9).

Matches weaker than rag.max_distance are dropped, so vague prompts don't pull in unrelated memory.
If Chroma or the embed model is down, /ask still answers - just without memory.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field

import chromadb
from chromadb.config import Settings as ChromaSettings

from src import llm
from src.settings import get_settings

log = logging.getLogger("twentyone.rag")

LABELS = {"conversations": "Past conversation", "documents": "Document", "coding_issues": "Coding issue"}

_client = None
_client_lock = threading.Lock()


@dataclass
class Retrieval:
    context: str = ""
    hits: list[dict] = field(default_factory=list)
    error: str | None = None

    @property
    def found(self) -> bool:
        return bool(self.context.strip())


def chroma():
    global _client
    with _client_lock:
        if _client is None:
            s = get_settings()
            _client = chromadb.HttpClient(host=s.chroma_host, port=s.chroma_port,
                                          settings=ChromaSettings(anonymized_telemetry=False))
        return _client


def reset_client(client=None) -> None:
    """Tests inject a fake client; None forces a reconnect."""
    global _client
    with _client_lock:
        _client = client


def collection(kind: str):
    s = get_settings().rag
    return chroma().get_or_create_collection(name=s.collections[kind], metadata={"hnsw:space": s.distance})


def search(query: str, k: int | None = None) -> list[dict]:
    """Raw top-k hits per collection with distances, ignoring max_distance. For tuning the cutoff."""
    s = get_settings().rag
    qvec = llm.embed([query], "query")[0]
    out = []
    for kind in ("conversations", "documents", "coding_issues"):
        col = collection(kind)
        n = min(k or s.top_k, col.count())
        if n == 0:
            continue
        res = col.query(query_embeddings=[qvec], n_results=n, include=["documents", "metadatas", "distances"])
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            out.append({"kind": kind, "source": (meta or {}).get("source", kind), "distance": round(float(dist), 4),
                        "kept": float(dist) <= s.max_distance, "preview": doc[:160]})
    return sorted(out, key=lambda h: h["distance"])


def retrieve(question: str) -> Retrieval:
    s = get_settings().rag
    try:
        qvec = llm.embed([question], "query")[0]
        hits: list[dict] = []
        for kind in ("conversations", "documents", "coding_issues"):
            col = collection(kind)
            if col.count() == 0:
                continue
            res = col.query(query_embeddings=[qvec], n_results=min(s.top_k, col.count()),
                            include=["documents", "metadatas", "distances"])
            for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
                if dist is not None and dist <= s.max_distance:
                    hits.append({"kind": kind, "text": doc, "source": (meta or {}).get("source", kind),
                                 "distance": round(float(dist), 4)})
    except Exception as exc:
        log.warning("retrieval skipped: %s", exc)
        return Retrieval(error=f"memory unavailable: {exc}")

    hits.sort(key=lambda h: h["distance"])
    parts, used, total = [], [], 0
    for h in hits:
        block = f"[{LABELS[h['kind']]} | {h['source']}]\n{h['text']}"
        if total + len(block) > s.max_context_chars:
            break
        parts.append(block)
        used.append({k: h[k] for k in ("kind", "source", "distance")})
        total += len(block)
    return Retrieval(context="\n---\n".join(parts), hits=used)
