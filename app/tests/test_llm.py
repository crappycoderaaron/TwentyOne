import threading
import time

import httpx
import pytest

from src import llm
from src.settings import get_settings


def test_chat_sends_role_options(fake_ollama):
    s = get_settings()
    fake_ollama.add_models(s.role("light").model)
    r = llm.chat("light", [{"role": "user", "content": "hi"}])
    body = fake_ollama.chat_calls()[-1]
    assert body["model"] == s.role("light").model
    assert body["options"]["num_ctx"] == s.role("light").num_ctx
    assert body["options"]["temperature"] == s.role("light").temperature
    assert body["think"] is False
    assert body["stream"] is False
    assert r.text.startswith("reply from") and r.role == "light" and r.fallback_from is None
    assert r.timings["tokens_per_s"] == 25.0 and r.timings["load_s"] == 1.0 and "queue_s" in r.timings


def test_think_not_sent_when_role_leaves_it_unset(fake_ollama):
    fake_ollama.add_models(get_settings().role("coder").model)
    llm.chat("coder", [{"role": "user", "content": "x"}])
    assert "think" not in fake_ollama.chat_calls()[-1]


def test_think_unsupported_is_retried_without_it(fake_ollama):
    m = get_settings().role("light").model
    fake_ollama.add_models(m)
    fake_ollama.no_think_models.add(m)
    assert llm.chat("light", [{"role": "user", "content": "x"}]).text
    assert "think" not in fake_ollama.chat_calls()[-1]


def test_fallback_when_model_missing(fake_ollama):
    s = get_settings()
    fake_ollama.add_models(s.role("light").model)          # coder not pulled
    r = llm.chat("coder", [{"role": "user", "content": "x"}])
    assert r.role == "light" and r.fallback_from == "coder"


def test_fallback_when_model_fails_to_load(fake_ollama):
    s = get_settings()
    fake_ollama.add_models(s.role("coder").model, s.role("light").model)
    fake_ollama.fail_models[s.role("coder").model] = (500, "llama runner process has terminated: out of memory")
    assert llm.chat("coder", [{"role": "user", "content": "x"}]).role == "light"


def test_no_fallback_left_raises_unavailable(fake_ollama):
    with pytest.raises(llm.ModelUnavailable, match="pull-models"):
        llm.chat("vision", [{"role": "user", "content": "x"}])


def test_other_errors_do_not_fall_back(fake_ollama):
    s = get_settings()
    fake_ollama.add_models(s.role("coder").model, s.role("light").model)
    fake_ollama.replies.append((500, "something unexpected"))
    with pytest.raises(llm.LLMError) as e:
        llm.chat("coder", [{"role": "user", "content": "x"}])
    assert not isinstance(e.value, llm.ModelUnavailable)


def test_images_attached_to_last_user_message(fake_ollama):
    fake_ollama.add_models(get_settings().role("vision").model)
    llm.chat("vision", [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}], images=[b"\x89PNG"])
    msgs = fake_ollama.chat_calls()[-1]["messages"]
    assert msgs[-1]["images"] == ["iVBORw=="] and "images" not in msgs[0]


def test_embed_uses_embed_instance_prefix_and_batches(fake_ollama, monkeypatch):
    rc = get_settings().role("embed")
    monkeypatch.setattr(rc, "batch_size", 2)
    vecs = llm.embed(["a", "b", "c"], "document")
    calls = [(b, body) for b, p, body in fake_ollama.calls if p == "/api/embed"]
    assert len(vecs) == 3 and len(calls) == 2
    assert all(base == "http://embed.test" for base, _ in calls)
    assert calls[0][1]["input"] == ["search_document: a", "search_document: b"]
    assert calls[0][1]["keep_alive"] == -1 and calls[0][1]["truncate"] is True
    llm.embed(["q"], "query")
    assert fake_ollama.calls[-1][2]["input"] == ["search_query: q"]


def test_one_generation_at_a_time(fake_ollama, monkeypatch):
    s = get_settings()
    fake_ollama.add_models(s.role("light").model)
    active, peak = [0], [0]
    original = fake_ollama.handle

    def slow(request):
        if request.url.path == "/api/chat":
            active[0] += 1
            peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            active[0] -= 1
        return original(request)

    llm.set_transport(httpx.MockTransport(slow))
    threads = [threading.Thread(target=llm.chat, args=("light", [{"role": "user", "content": "x"}]))
               for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert peak[0] == 1


def test_busy_when_queue_timeout_expires(fake_ollama, monkeypatch):
    monkeypatch.setattr(get_settings().backend, "queue_timeout_s", 0.05)
    llm._gen_lock.acquire()
    try:
        with pytest.raises(llm.Busy):
            llm.chat("light", [{"role": "user", "content": "x"}])
    finally:
        llm._gen_lock.release()


def test_unreachable_backend(monkeypatch):
    def boom(request):
        raise httpx.ConnectError("refused")
    llm.set_transport(httpx.MockTransport(boom))
    with pytest.raises(llm.BackendUnreachable):
        llm.tags("http://ollama.test")


def test_warm_uses_same_options(fake_ollama):
    s = get_settings()
    fake_ollama.add_models(s.role("coder").model)
    r = llm.warm("coder")
    body = fake_ollama.chat_calls()[-1]
    assert body["messages"] == [] and body["options"]["num_ctx"] == s.role("coder").num_ctx
    assert r.timings["load_s"] == 2.0


def test_tags_ps_pull(fake_ollama):
    assert "nomic-embed-text:latest" in llm.tags("http://embed.test")
    seen = []
    llm.pull("qwen3:8b", "http://ollama.test", seen.append)
    assert seen[-1]["status"] == "success" and "qwen3:8b" in llm.tags("http://ollama.test")


def test_normalize_model():
    assert llm.normalize_model("nomic-embed-text") == "nomic-embed-text:latest"
    assert llm.normalize_model("qwen3:8b") == "qwen3:8b"
    assert llm.normalize_model("hf.co/user/repo:Q4") == "hf.co/user/repo:Q4"
