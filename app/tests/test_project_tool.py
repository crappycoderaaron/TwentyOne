import json

import pytest

import src.tools.project_tool as project_tool
from conftest import FakeModel
from src.tools.project_tool import create_project, extract_json_array

STEPS = [
    {"type": "create_folder", "path": "MyApp"},
    {"type": "create_file", "path": "MyApp/main.py", "content": "print(1)"},
]


@pytest.mark.parametrize("text", [
    json.dumps(STEPS),
    "```json\n" + json.dumps(STEPS) + "\n```",
    "```\n" + json.dumps(STEPS) + "\n```",
    "Here is the plan:\n" + json.dumps(STEPS) + "\nHope that helps!",
    json.dumps(STEPS, indent=2),
])
def test_extract_json_array_tolerates_wrapping(text):
    assert extract_json_array(text) == STEPS


@pytest.mark.parametrize("text", ["", "no json here", '{"type": "create_folder"}'])
def test_extract_json_array_without_array_raises_value_error(text):
    with pytest.raises(ValueError, match="No JSON array"):
        extract_json_array(text)


def test_extract_json_array_invalid_json_raises():
    with pytest.raises(json.JSONDecodeError):
        extract_json_array('[{"type": "create_folder", "path": }]')


@pytest.fixture
def plan(monkeypatch, workspace):
    def _plan(output):
        model = FakeModel(output)
        monkeypatch.setattr(project_tool, "get_chat_model", lambda: model)
        return model
    return _plan


def test_create_project_executes_plan(plan, workspace):
    model = plan(json.dumps(STEPS))
    result = create_project("a python app", "MyApp")

    assert result["status"] == "done"
    assert result["steps_total"] == 2
    assert result["steps_ok"] == 2
    assert result["steps_failed"] == 0
    assert (workspace / "MyApp/main.py").read_text() == "print(1)"
    assert [s["action"] for s in result["log"]] == ["create_folder", "create_file"]

    prompt = model.calls[0]["messages"][0]["content"]
    assert "User request: a python app" in prompt
    assert "Project name: MyApp" in prompt


def test_create_project_counts_failed_steps(plan, workspace, tmp_path):
    plan(json.dumps(STEPS + [
        {"type": "create_file", "path": "../../escape.txt", "content": "x"},
        {"type": "rm", "path": "MyApp"},
    ]))
    result = create_project("x", "MyApp")
    assert result["steps_ok"] == 2
    assert result["steps_failed"] == 2
    assert result["log"][2]["result"] == "error"
    assert "outside workspace" in result["log"][2]["error"]
    assert not (tmp_path.parent / "escape.txt").exists()


def test_create_project_invalid_model_output_returns_error(plan):
    plan("Sorry, I can't do that.")
    result = create_project("x", "MyApp")
    assert result["status"] == "error"
    assert result["raw_output"] == "Sorry, I can't do that."


def test_create_project_truncates_raw_output(plan):
    plan("x" * 2000)
    assert len(create_project("x", "MyApp")["raw_output"]) == 500


def test_create_project_empty_plan(plan):
    plan("[]")
    result = create_project("x", "MyApp")
    assert result["status"] == "done"
    assert result["steps_total"] == 0


@pytest.mark.parametrize("output", ['["create MyApp"]', "[1, 2]", "[null]"])
def test_create_project_non_object_steps_return_error_not_crash(plan, output):
    # Tool functions report errors in the result dict instead of raising (AGENTS.md).
    plan(output)
    result = create_project("x", "MyApp")
    assert result["status"] in ("done", "error")
    assert result.get("steps_ok", 0) == 0
