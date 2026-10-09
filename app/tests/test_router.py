"""T2.3: routing table against the real config/routing.yaml. If you retune the rules, update this table."""
import json

import pytest

from src import router
from src.settings import ConfigError, get_settings

CASES = [
    # (prompt, expected role)  -- light / default
    ("who is superman", "light"),
    ("what is the capital of france", "light"),
    ("summarize this paragraph for me: the meeting moved to friday", "light"),
    ("translate 'good morning' to tamil", "light"),
    ("rewrite this email to sound more polite", "light"),
    ("hi there, how are you", "light"),
    ("define idempotent", "light"),
    # coder
    ("Traceback (most recent call last):\n  File 'a.py'\nModuleNotFoundError: No module named 'x'", "coder"),
    ("refactor this function to be async", "coder"),
    ("write a unit test for my parser in python", "coder"),
    ("```python\nprint(x)\n```\nwhy does this fail", "coder"),
    ("how do I fix a module not found error", "coder"),
    ("how do I fix cannot find module express", "coder"),
    ("fix the bug in auth.py", "coder"),
    ("scaffold a FastAPI project", "coder"),
    ("write a dockerfile for a node app", "coder"),
    ("debug this NullReferenceException in my C# code", "coder"),
    ("implement a regex that matches emails", "coder"),
    ("compare these two python functions", "coder"),
    # reasoner
    ("compare microservices and a monolith architecture for my wallet app, pros and cons", "reasoner"),
    ("deep dive into the trade-offs of event sourcing", "reasoner"),
    ("what is the root cause of a deadlock in general", "reasoner"),
    ("design a caching strategy for a read-heavy API", "reasoner"),
    ("should i learn kubernetes or terraform next, explain in detail", "reasoner"),
    ("explain in detail the root cause of that session bug", "reasoner"),
    # overrides (prefix is stripped)
    ("/code what is 2+2", "coder"),
    ("/fast explain the architecture of linux", "light"),
    ("/deep hi", "reasoner"),
    ("   /CODE  refactor this", "coder"),
    ("/codex is not an override", "light"),
]


@pytest.mark.parametrize("prompt,expected", CASES)
def test_routing_table(prompt, expected):
    assert router.decide(prompt).role == expected


def test_table_size_meets_t23():
    roles = [e for _, e in CASES]
    assert len(CASES) >= 25
    assert all(roles.count(r) >= 5 for r in ("light", "coder", "reasoner"))


def test_override_strips_prefix():
    d = router.decide("/code   write fizzbuzz")
    assert d.prompt == "write fizzbuzz" and d.reason == "override /code"


def test_image_goes_to_vision():
    assert router.decide("what is wrong with this layout", has_image=True).role == "vision"


def test_override_beats_image():
    assert router.decide("/fast describe it", has_image=True).role == "light"


def test_role_field_wins_and_unknown_role_rejected():
    assert router.decide("who is superman", role="reasoner").reason == "role field"
    with pytest.raises(ConfigError):
        router.decide("x", role="nope")


def test_tie_uses_tie_break_order():
    d = router.decide("refactor the architecture")
    assert d.scores["coder"] == d.scores["reasoner"]
    assert d.role == "coder" and d.reason.startswith("tie-break")


def test_long_prompt_bonus():
    short = "there is a bug somewhere"
    assert router.decide(short).role == "light"
    assert router.decide(short + " " + "lorem ipsum " * 140).role == "coder"


def test_decisions_are_logged():
    router.decide("who is superman")
    s = get_settings()
    lines = (s.paths.log_dir / s.routing.log_file).read_text().splitlines()
    rec = json.loads(lines[-1])
    assert rec["role"] == "light" and "ts" in rec and rec["prompt"] == "who is superman"


def test_unwritable_log_does_not_break_routing(monkeypatch, tmp_path):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x")
    monkeypatch.setattr(get_settings().paths, "log_dir", blocker)
    assert router.decide("who is superman").role == "light"


def test_classifier_picks_within_ambiguous_band(fake_ollama, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s.routing.classifier, "enabled", True)
    fake_ollama.add_models(s.role("router").model)
    fake_ollama.replies.append({"role": "reasoner"})
    d = router.decide("refactor the architecture")
    assert d.role == "reasoner" and d.reason.startswith("classifier")
    body = fake_ollama.chat_calls()[-1]
    assert body["format"]["properties"]["role"]["enum"] == ["coder", "reasoner"]


def test_classifier_failure_falls_back_to_tie_break(fake_ollama, monkeypatch):
    monkeypatch.setattr(get_settings().routing.classifier, "enabled", True)
    # router model not pulled and its fallback 'light' not pulled either -> classifier fails quietly
    d = router.decide("refactor the architecture")
    assert d.role == "coder" and d.reason.startswith("tie-break")
