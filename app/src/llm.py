"""Thin Ollama client.

Code asks for a ROLE; config maps role -> model + options. Fallbacks come from config.
One generation runs at a time (a single lock) so a model swap can't race another request.
Embeddings go to a separate CPU instance and don't take the lock (D-011).
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable

import httpx

from src.settings import Role, get_settings

log = logging.getLogger("twentyone.llm")

_NS = 1e9
_LOAD_FAILURE_HINTS = ("out of memory", "failed to load", "unable to load", "error loading", "llama runner",
                       "model requires more system memory", "cudaMalloc", "insufficient memory")


class LLMError(RuntimeError):
    status_code = 502


class Busy(LLMError):
    status_code = 503


class BackendUnreachable(LLMError):
    status_code = 503


class Timeout(LLMError):
    status_code = 504


class ModelUnavailable(LLMError):
    """The model is not pulled or failed to load. Fallbacks are tried for this error only."""
    status_code = 503


@dataclass
class ChatResult:
    text: str
    role: str
    model: str
    timings: dict = field(default_factory=dict)
    fallback_from: str | None = None
    thinking: str | None = None


_gen_lock = threading.Lock()
_clients: dict[str, httpx.Client] = {}
_clients_lock = threading.Lock()
_transport: httpx.BaseTransport | None = None


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Tests inject an httpx.MockTransport here."""
    global _transport
    with _clients_lock:
        for c in _clients.values():
            c.close()
        _clients.clear()
        _transport = transport


def _client(base_url: str) -> httpx.Client:
    with _clients_lock:
        client = _clients.get(base_url)
        if client is None:
            b = get_settings().backend
            client = httpx.Client(
                base_url=base_url,
                timeout=httpx.Timeout(b.request_timeout_s, connect=b.connect_timeout_s),
                transport=_transport,
            )
            _clients[base_url] = client
        return client


def normalize_model(name: str) -> str:
    """'qwen3:8b' stays, 'nomic-embed-text' -> 'nomic-embed-text:latest' (how Ollama lists it)."""
    last = name.rsplit("/", 1)[-1]
    return name if ":" in last else f"{name}:latest"


def _options(role: Role, max_tokens: int | None = None) -> dict:
    opts: dict = {}
    if role.num_ctx is not None:
        opts["num_ctx"] = role.num_ctx
    if role.temperature is not None:
        opts["temperature"] = role.temperature
    if role.num_gpu is not None:
        opts["num_gpu"] = role.num_gpu
    if max_tokens is not None:
        opts["num_predict"] = max_tokens
    return opts


def _keep_alive(role: Role):
    return role.keep_alive if role.keep_alive is not None else get_settings().backend.keep_alive


def timings_from(data: dict) -> dict:
    eval_count = int(data.get("eval_count") or 0)
    eval_ns = int(data.get("eval_duration") or 0)
    prompt_count = int(data.get("prompt_eval_count") or 0)
    prompt_ns = int(data.get("prompt_eval_duration") or 0)
    return {
        "total_s": round((data.get("total_duration") or 0) / _NS, 2),
        "load_s": round((data.get("load_duration") or 0) / _NS, 2),
        "prompt_tokens": prompt_count,
        "prompt_tokens_per_s": round(prompt_count / (prompt_ns / _NS), 1) if prompt_ns else None,
        "eval_tokens": eval_count,
        "tokens_per_s": round(eval_count / (eval_ns / _NS), 1) if eval_ns else None,
    }


def _error_text(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict) and data.get("error"):
            return str(data["error"])
    except (json.JSONDecodeError, ValueError):
        pass
    return resp.text[:500] or f"HTTP {resp.status_code}"


def _post(base_url: str, path: str, payload: dict, timeout: float | None = None) -> httpx.Response:
    try:
        kwargs = {"timeout": timeout} if timeout is not None else {}
        return _client(base_url).post(path, json=payload, **kwargs)
    except httpx.TimeoutException as exc:
        raise Timeout(f"Ollama at {base_url} timed out on {path}") from exc
    except httpx.TransportError as exc:
        raise BackendUnreachable(f"cannot reach Ollama at {base_url}: {exc}") from exc


def _raise_for(resp: httpx.Response, model: str) -> None:
    if resp.status_code < 400:
        return
    err = _error_text(resp)
    low = err.lower()
    if resp.status_code == 404 or ("not found" in low and "model" in low):
        raise ModelUnavailable(f"model '{model}' is not pulled (run scripts/pull-models.sh)")
    if any(h.lower() in low for h in _LOAD_FAILURE_HINTS):
        raise ModelUnavailable(f"model '{model}' failed to load: {err}")
    raise LLMError(f"Ollama error {resp.status_code} for '{model}': {err}")


def _attach_images(messages: list[dict], images: Iterable[bytes] | None) -> list[dict]:
    msgs = [dict(m) for m in messages]
    imgs = [base64.b64encode(b).decode("ascii") for b in (images or [])]
    if imgs:
        for m in reversed(msgs):
            if m.get("role") == "user":
                m["images"] = imgs
                break
        else:
            msgs.append({"role": "user", "content": "", "images": imgs})
    return msgs


def _chat_once(role_name: str, role: Role, messages: list[dict], fmt, timeout, max_tokens,
               fallback_from: str | None) -> ChatResult:
    payload: dict = {
        "model": role.model,
        "messages": messages,
        "stream": False,
        "options": _options(role, max_tokens),
        "keep_alive": _keep_alive(role),
    }
    if role.think is not None:
        payload["think"] = role.think
    if fmt is not None:
        payload["format"] = fmt
    base = get_settings().base_url_for(role_name)
    resp = _post(base, "/api/chat", payload, timeout)
    if resp.status_code == 400 and "think" in payload and "does not support thinking" in _error_text(resp).lower():
        log.warning("model %s does not support `think`; retrying without it (fix the role config)", role.model)
        payload.pop("think")
        resp = _post(base, "/api/chat", payload, timeout)
    _raise_for(resp, role.model)
    data = resp.json()
    msg = data.get("message") or {}
    return ChatResult(
        text=msg.get("content") or "",
        role=role_name,
        model=role.model,
        timings=timings_from(data),
        fallback_from=fallback_from,
        thinking=msg.get("thinking") or None,
    )


def chat(role: str, messages: list[dict], *, images: Iterable[bytes] | None = None, format=None,
         timeout: float | None = None, max_tokens: int | None = None) -> ChatResult:
    """Run one chat completion for a role, trying fallbacks if the model is missing or won't load."""
    s = get_settings()
    chain = [role] + [r for r in s.fallbacks.get(role, []) if r != role]
    msgs = _attach_images(messages, images)
    waited = time.monotonic()
    if not _gen_lock.acquire(timeout=s.backend.queue_timeout_s):
        raise Busy(f"another request has held the model for over {s.backend.queue_timeout_s:.0f}s; retry later")
    queue_s = round(time.monotonic() - waited, 2)
    try:
        errors = []
        for r in chain:
            rc = s.role(r)
            try:
                result = _chat_once(r, rc, msgs, format, timeout, max_tokens, role if r != role else None)
                result.timings["queue_s"] = queue_s
                return result
            except ModelUnavailable as exc:
                log.warning("role %s unavailable: %s", r, exc)
                errors.append(f"{r}: {exc}")
        raise ModelUnavailable("; ".join(errors))
    finally:
        _gen_lock.release()


def embed(texts: list[str], kind: str = "document") -> list[list[float]]:
    """Embed texts with the `embed` role. kind='query' or 'document' selects the nomic prefix."""
    if not texts:
        return []
    s = get_settings()
    rc = s.role("embed")
    prefix = rc.prefix_query if kind == "query" else rc.prefix_document
    base = s.base_url_for("embed")
    out: list[list[float]] = []
    for i in range(0, len(texts), rc.batch_size):
        batch = [prefix + t for t in texts[i:i + rc.batch_size]]
        payload = {"model": rc.model, "input": batch, "truncate": True, "keep_alive": _keep_alive(rc)}
        opts = _options(rc)
        if opts:
            payload["options"] = opts
        resp = _post(base, "/api/embed", payload)
        _raise_for(resp, rc.model)
        vectors = resp.json().get("embeddings") or []
        if len(vectors) != len(batch):
            raise LLMError(f"embed returned {len(vectors)} vectors for {len(batch)} inputs")
        out.extend(vectors)
    return out


def _get(base_url: str, path: str) -> dict:
    try:
        resp = _client(base_url).get(path, timeout=15)
    except httpx.TimeoutException as exc:
        raise Timeout(f"Ollama at {base_url} timed out on {path}") from exc
    except httpx.TransportError as exc:
        raise BackendUnreachable(f"cannot reach Ollama at {base_url}: {exc}") from exc
    if resp.status_code >= 400:
        raise LLMError(f"Ollama error {resp.status_code} on {path}: {_error_text(resp)}")
    return resp.json()


def tags(base_url: str) -> set[str]:
    """Models pulled on one Ollama instance (normalized names)."""
    data = _get(base_url, "/api/tags")
    names = set()
    for m in data.get("models") or []:
        for key in ("name", "model"):
            if m.get(key):
                names.add(normalize_model(m[key]))
    return names


def ps(base_url: str) -> list[dict]:
    """Models currently loaded on one Ollama instance."""
    return _get(base_url, "/api/ps").get("models") or []


def warm(role: str) -> ChatResult:
    """Load a role's model with its own options (same num_ctx, so the next request doesn't reload)."""
    s = get_settings()
    rc = s.role(role)
    if role == "embed":
        embed(["warm-up"], "query")
        return ChatResult(text="", role=role, model=rc.model)
    if not _gen_lock.acquire(timeout=s.backend.queue_timeout_s):
        raise Busy("generation slot busy")
    try:
        payload = {"model": rc.model, "messages": [], "options": _options(rc), "keep_alive": _keep_alive(rc),
                   "stream": False}
        resp = _post(s.base_url_for(role), "/api/chat", payload)
        _raise_for(resp, rc.model)
        return ChatResult(text="", role=role, model=rc.model, timings=timings_from(resp.json()))
    finally:
        _gen_lock.release()


def unload(model: str, base_url: str) -> None:
    resp = _post(base_url, "/api/generate", {"model": model, "keep_alive": 0})
    _raise_for(resp, model)


def pull(model: str, base_url: str, on_progress: Callable[[dict], None] | None = None) -> None:
    """Stream an Ollama pull, calling on_progress for each status line."""
    try:
        with _client(base_url).stream("POST", "/api/pull", json={"model": model, "stream": True},
                                      timeout=httpx.Timeout(None, connect=10)) as resp:
            if resp.status_code >= 400:
                resp.read()
                raise LLMError(f"pull {model} failed: {_error_text(resp)}")
            for line in resp.iter_lines():
                if not line.strip():
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise LLMError(f"pull {model} failed: {event['error']}")
                if on_progress:
                    on_progress(event)
    except httpx.TransportError as exc:
        raise BackendUnreachable(f"cannot reach Ollama at {base_url}: {exc}") from exc
