import pytest

from src.tools.file_tool import (
    PathEscapeError, create_file, create_folder, execute_action, safe_resolve,
)


@pytest.mark.parametrize("rel", ["a.txt", "a/b/c.py", "./a/../b.txt", "a/"])
def test_safe_resolve_accepts_paths_inside_workspace(workspace, rel):
    target = safe_resolve(rel)
    assert target == (workspace / rel).resolve()


@pytest.mark.parametrize("rel", [
    "../outside.txt",
    "a/../../outside.txt",
    "/etc/passwd",
])
def test_safe_resolve_rejects_escapes(workspace, rel):
    with pytest.raises(PathEscapeError):
        safe_resolve(rel)


def test_safe_resolve_rejects_sibling_dir_sharing_name_prefix(workspace):
    # workspace is <tmp>/workspace; <tmp>/workspace-evil is outside it
    # even though its path string starts with the workspace path.
    with pytest.raises(PathEscapeError):
        safe_resolve("../workspace-evil/x.txt")


def test_safe_resolve_rejects_symlink_out_of_workspace(workspace, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (workspace / "link").symlink_to(outside)
    with pytest.raises(PathEscapeError):
        safe_resolve("link/x.txt")


def test_create_folder_makes_parents(workspace):
    result = create_folder("p/q/r")
    assert result["status"] == "ok"
    assert (workspace / "p/q/r").is_dir()


def test_create_folder_is_idempotent(workspace):
    create_folder("p")
    assert create_folder("p")["status"] == "ok"


def test_create_file_writes_content_and_parents(workspace):
    result = create_file("proj/src/main.py", "print('hé')\n")
    path = workspace / "proj/src/main.py"
    assert result["status"] == "ok"
    assert path.read_text(encoding="utf-8") == "print('hé')\n"
    assert result["bytes_written"] == len("print('hé')\n".encode("utf-8"))


def test_create_file_defaults_to_empty(workspace):
    assert create_file("empty.txt")["bytes_written"] == 0
    assert (workspace / "empty.txt").read_text() == ""


@pytest.mark.parametrize("func", [create_file, create_folder])
def test_escape_returns_error_and_writes_nothing(workspace, tmp_path, func):
    result = func("../escaped")
    assert result["status"] == "error"
    assert "outside workspace" in result["error"]
    assert not (tmp_path / "escaped").exists()


def test_create_file_on_existing_directory_returns_error(workspace):
    (workspace / "d").mkdir()
    result = create_file("d", "x")
    assert result["status"] == "error"


@pytest.mark.parametrize("action, created", [
    ({"type": "create_folder", "path": "f"}, "f"),
    ({"type": "create_file", "path": "f.txt", "content": "x"}, "f.txt"),
    ({"type": "create_file", "path": "g.txt"}, "g.txt"),
])
def test_execute_action_dispatches(workspace, action, created):
    assert execute_action(action)["status"] == "ok"
    assert (workspace / created).exists()


@pytest.mark.parametrize("action", [{"type": "delete", "path": "x"}, {}])
def test_execute_action_unknown_type(workspace, action):
    result = execute_action(action)
    assert result["status"] == "error"
    assert "Unknown action type" in result["error"]
