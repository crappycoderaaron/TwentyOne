import os

import pytest

from src.tools import file_tool
from src.tools.file_tool import FileToolError


def test_creates_file_and_folder():
    assert file_tool.create_folder("proj/src")["path"] == "proj/src"
    r = file_tool.create_file("proj/src/main.py", "print('hi')\n")
    assert r["status"] == "ok" and r["bytes"] == 12 and r["overwritten"] is False
    assert (file_tool.workspace() / "proj/src/main.py").read_text() == "print('hi')\n"


@pytest.mark.parametrize("bad", ["../escape.txt", "a/../../escape.txt", "/etc/passwd", "C:/Windows/x.txt",
                                 "..\\escape.txt", "", "   ", ".", ".plans/x.json"])
def test_rejects_unsafe_paths(bad):
    with pytest.raises(FileToolError):
        file_tool.create_file(bad, "x")


def test_prefix_trick_is_rejected(tmp_path):
    # F10: '/app/workspace-evil' passed a startswith() check
    evil = file_tool.workspace().parent / (file_tool.workspace().name + "-evil")
    evil.mkdir()
    with pytest.raises(FileToolError):
        file_tool.create_file(f"../{evil.name}/x.txt", "x")
    assert not (evil / "x.txt").exists()


def test_symlink_escape_is_rejected(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(outside, file_tool.workspace() / "link")
    with pytest.raises(FileToolError, match="symlink"):
        file_tool.create_file("link/pwned.txt", "x")
    assert not (outside / "pwned.txt").exists()


def test_no_silent_overwrite():
    file_tool.create_file("a.txt", "one")
    with pytest.raises(FileToolError, match="exists"):
        file_tool.create_file("a.txt", "two")
    assert file_tool.create_file("a.txt", "two", overwrite=True)["overwritten"] is True
    assert (file_tool.workspace() / "a.txt").read_text() == "two"


def test_size_limit():
    with pytest.raises(FileToolError, match="limit"):
        file_tool.create_file("big.txt", "x" * (file_tool.MAX_FILE_BYTES + 1))


def test_execute_action_reports_errors_instead_of_raising():
    assert file_tool.execute_action({"type": "create_file", "path": "../x", "content": ""})["status"] == "error"
    assert file_tool.execute_action({"type": "delete_everything"})["status"] == "error"
    assert file_tool.execute_action({"type": "create_folder", "path": "ok"})["status"] == "ok"
