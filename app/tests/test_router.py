import pytest

from src.router import build_prompt, choose_role


@pytest.mark.parametrize("question, has_image, expected", [
    ("what is a list comprehension", False, "coder_light"),
    ("Explain in detail how asyncio works", False, "coder_heavy"),
    ("ROOT CAUSE of this segfault?", False, "coder_heavy"),
    ("please scaffold a flask app", False, "coder_heavy"),
    ("what is this", True, "vision"),
    ("explain in detail this screenshot", True, "vision"),
    ("", False, "coder_light"),
])
def test_choose_role(question, has_image, expected):
    assert choose_role(question, has_image=has_image) == expected


def test_build_prompt_with_context_includes_memory_and_question():
    prompt = build_prompt("how do I fix X?", "[Documents]\nfix X by Y")
    assert "Retrieved memory:\n[Documents]\nfix X by Y" in prompt
    assert prompt.endswith("Question: how do I fix X?\nAnswer:")


@pytest.mark.parametrize("context", ["", "   ", "\n\n"])
def test_build_prompt_without_context_is_bare_question(context):
    assert build_prompt("hi", context) == "Question: hi\nAnswer:"
