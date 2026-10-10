"""In-memory stand-ins for Ollama (via httpx.MockTransport) and Chroma, so tests need no services."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import deque

import httpx

DIM = 64


def fake_vector(text: str) -> list[float]:
    """Deterministic bag-of-words vector: texts sharing words are close under cosine distance."""
    v = [0.0] * DIM
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in ("search", "query", "document"):
            continue
        v[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


class FakeOllama:
    """Emulates the Ollama endpoints llm.py uses. Inspect .calls; queue replies with .replies."""

    def __init__(self):
        self.models = {"http://ollama.test": set(), "http://embed.test": {"nomic-embed-text:latest"}}
        self.loaded: dict[str, list[dict]] = {"http://ollama.test": [], "http://embed.test": []}
        self.calls: list[tuple[str, str, dict]] = []
        self.replies: deque = deque()          # str, dict (raw JSON body) or Exception-like (status, error)
        self.fail_models: dict[str, tuple[int, str]] = {}
        self.no_think_models: set[str] = set()

    def add_models(self, *names, base="http://ollama.test"):
        for n in names:
            self.models[base].add(n if ":" in n.rsplit("/", 1)[-1] else n + ":latest")

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _has(self, base, model):
        m = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
        return m in self.models[base]

    def handle(self, request: httpx.Request) -> httpx.Response:
        base = f"{request.url.scheme}://{request.url.host}"
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        self.calls.append((base, path, body))
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m, "model": m} for m in sorted(self.models[base])]})
        if path == "/api/ps":
            return httpx.Response(200, json={"models": self.loaded[base]})
        if path == "/api/generate":
            self.loaded[base] = [m for m in self.loaded[base] if m["name"] != body.get("model")]
            return httpx.Response(200, json={"done": True})
        if path == "/api/pull":
            self.add_models(body["model"], base=base)
            lines = [{"status": "pulling manifest"},
                     {"status": "downloading", "digest": "sha256:abc", "total": 100, "completed": 50},
                     {"status": "downloading", "digest": "sha256:abc", "total": 100, "completed": 100},
                     {"status": "success"}]
            return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())
        model = body.get("model", "")
        if model in self.fail_models:
            code, err = self.fail_models[model]
            return httpx.Response(code, json={"error": err})
        if not self._has(base, model):
            return httpx.Response(404, json={"error": f"model '{model}' not found"})
        if path == "/api/embed":
            inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
            return httpx.Response(200, json={"model": model, "embeddings": [fake_vector(t) for t in inputs]})
        if path == "/api/chat":
            if "think" in body and model in self.no_think_models:
                return httpx.Response(400, json={"error": f'"{model}" does not support thinking'})
            name = model if ":" in model else model + ":latest"
            if not any(m["name"] == name for m in self.loaded[base]):
                self.loaded[base] = [{"name": name, "model": name, "size": 10_000_000_000,
                                      "size_vram": 6_000_000_000}]
            if not body.get("messages"):
                return httpx.Response(200, json={"model": model, "done": True, "load_duration": 2_000_000_000})
            reply = self.replies.popleft() if self.replies else f"reply from {model}"
            if isinstance(reply, tuple):
                return httpx.Response(reply[0], json={"error": reply[1]})
            content = json.dumps(reply) if isinstance(reply, (dict, list)) else str(reply)
            return httpx.Response(200, json={
                "model": model, "message": {"role": "assistant", "content": content}, "done": True,
                "total_duration": 3_000_000_000, "load_duration": 1_000_000_000,
                "prompt_eval_count": 40, "prompt_eval_duration": 200_000_000,
                "eval_count": 50, "eval_duration": 2_000_000_000})
        return httpx.Response(404, json={"error": f"unknown path {path}"})

    def chat_calls(self):
        return [b for _, p, b in self.calls if p == "/api/chat"]


class FakeCollection:
    def __init__(self, name, metadata=None):
        self.name = name
        self.metadata = metadata or {}
        self.rows: dict[str, dict] = {}

    def count(self):
        return len(self.rows)

    def upsert(self, ids, documents, metadatas, embeddings):
        assert len(ids) == len(set(ids)), "duplicate ids in one upsert"
        for i, d, m, e in zip(ids, documents, metadatas, embeddings):
            self.rows[i] = {"document": d, "metadata": m, "embedding": e}

    def get(self, ids=None, where=None, include=None):
        keys = list(self.rows) if ids is None else [i for i in ids if i in self.rows]
        if where:
            keys = [k for k in keys if all(self.rows[k]["metadata"].get(a) == b for a, b in where.items())]
        return {"ids": keys}

    def delete(self, ids):
        for i in ids:
            self.rows.pop(i, None)

    def query(self, query_embeddings, n_results, include=None):
        q = query_embeddings[0]
        scored = []
        for k, r in self.rows.items():
            dot = sum(a * b for a, b in zip(q, r["embedding"]))
            scored.append((1.0 - dot, k))
        scored.sort()
        top = scored[:n_results]
        return {"ids": [[k for _, k in top]], "documents": [[self.rows[k]["document"] for _, k in top]],
                "metadatas": [[self.rows[k]["metadata"] for _, k in top]], "distances": [[d for d, _ in top]]}


class FakeChroma:
    def __init__(self):
        self.collections: dict[str, FakeCollection] = {}

    def get_or_create_collection(self, name, metadata=None, **_):
        if name not in self.collections:
            self.collections[name] = FakeCollection(name, metadata)
        return self.collections[name]

    def heartbeat(self):
        return 1
