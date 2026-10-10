import json

import pytest

from src.settings import get_settings
from src.tools import file_tool, project_builder as pb

PLAN = {"summary": "A tiny hello world script.",
        "files": [{"path": "README.md", "purpose": "how to run"},
                  {"path": "src/hello.py", "purpose": "prints hello"}]}


@pytest.fixture
def coder(fake_ollama):
    fake_ollama.add_models(get_settings().role("coder").model)
    return fake_ollama


def test_plan_writes_only_the_manifest(coder):
    coder.replies.append(PLAN)
    m = pb.plan("hello world python script", "vtest")
    assert len(m["plan_id"]) == 12 and m["status"] == "planned"
    assert [f["path"] for f in m["files"]] == ["README.md", "src/hello.py"]
    assert not (file_tool.workspace() / "vtest").exists()
    saved = json.loads((file_tool.workspace() / ".plans" / f"{m['plan_id']}.json").read_text())
    assert saved["request"] == "hello world python script"
    body = coder.chat_calls()[-1]
    assert body["format"] == pb.PLAN_SCHEMA and body["model"] == get_settings().role("coder").model


def test_plan_retries_invalid_output_then_succeeds(coder):
    coder.replies.extend(["not json at all", {"summary": "x", "files": [{"path": "../evil", "purpose": "p"}]}, PLAN])
    m = pb.plan("x", "retry")
    assert m["plan_attempts"] == 3
    last = coder.chat_calls()[-1]["messages"][-1]["content"]
    assert "rejected" in last and ".." in last


def test_plan_gives_up_after_max_attempts(coder):
    coder.replies.extend(["nope"] * get_settings().project.max_attempts)
    with pytest.raises(pb.ProjectError, match="attempts"):
        pb.plan("x", "fail")


def test_plan_caps_file_count(coder, monkeypatch):
    monkeypatch.setattr(get_settings().project, "max_files", 1)
    monkeypatch.setattr(get_settings().project, "max_attempts", 1)
    coder.replies.append(PLAN)
    with pytest.raises(pb.ProjectError, match="limit"):
        pb.plan("x", "capped")


@pytest.mark.parametrize("name", ["", "../x", "a b", "-lead", "x" * 65])
def test_bad_project_names(coder, name):
    with pytest.raises(pb.ProjectError):
        pb.plan("x", name)


def test_approve_generates_one_file_per_call_and_tracks_status(coder):
    coder.replies.extend([PLAN, {"content": "# Hello\nRun it.\n"}, {"content": "```python\nprint('hello')\n```"}])
    m = pb.plan("hello", "proj")
    done = pb.approve(m["plan_id"], background=False)
    assert done["status"] == "done"
    assert [f["status"] for f in done["files"]] == ["done", "done"]
    root = file_tool.workspace() / "proj"
    assert (root / "README.md").read_text().startswith("# Hello")
    assert (root / "src/hello.py").read_text() == "print('hello')\n"      # fences stripped
    file_calls = coder.chat_calls()[1:]
    assert len(file_calls) == 2 and all(c["format"] == pb.FILE_SCHEMA for c in file_calls)
    assert "README.md" in file_calls[1]["messages"][1]["content"]          # sees already-written files


def test_failed_file_does_not_stop_the_rest_and_resume_finishes(coder, monkeypatch):
    monkeypatch.setattr(get_settings().project, "max_attempts", 1)
    coder.replies.extend([PLAN, "garbage", {"content": "print(1)\n"}])
    m = pb.plan("x", "partial")
    out = pb.approve(m["plan_id"], background=False)
    assert out["status"] == "partial"
    assert [f["status"] for f in out["files"]] == ["failed", "done"]
    coder.replies.append({"content": "# fixed\n"})
    out = pb.resume(m["plan_id"], background=False)
    assert out["status"] == "done"
    assert len(coder.chat_calls()) == 4                                    # the done file was not regenerated


def test_approve_with_edits_and_state_rules(coder):
    coder.replies.extend([PLAN, {"content": "print(2)\n"}])
    m = pb.plan("x", "edited")
    with pytest.raises(pb.Conflict):
        pb.resume(m["plan_id"], background=False)
    out = pb.approve(m["plan_id"], remove=["README.md"], background=False)
    assert [f["path"] for f in out["files"]] == ["src/hello.py"]
    with pytest.raises(pb.Conflict):
        pb.approve(m["plan_id"], background=False)


def test_existing_user_files_are_not_overwritten(coder):
    file_tool.create_file("mine/README.md", "my own readme")
    coder.replies.extend([PLAN, {"content": "# generated\n"}, {"content": "print(3)\n"}])
    m = pb.plan("x", "mine")
    assert m["folder_existed"] is True
    out = pb.approve(m["plan_id"], background=False)
    assert out["files"][0]["status"] == "failed" and "exists" in out["files"][0]["error"]
    assert (file_tool.workspace() / "mine/README.md").read_text() == "my own readme"


def test_unknown_plan_id():
    with pytest.raises(pb.NotFound):
        pb.load("../../etc/passwd")
    with pytest.raises(pb.NotFound):
        pb.load("0123456789ab")
