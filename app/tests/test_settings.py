import shutil

import pytest
import yaml

from src.settings import ConfigError, deep_merge, load_settings, reload_settings


def _copy_config(tmp_path, monkeypatch):
    from tests.conftest import _config_dir
    dst = tmp_path / "cfg"
    shutil.copytree(_config_dir(), dst)
    monkeypatch.setenv("CONFIG_DIR", str(dst))
    return dst


def _edit(path, fn):
    data = yaml.safe_load(path.read_text())
    fn(data)
    path.write_text(yaml.safe_dump(data))


def test_shipped_config_is_valid_and_clean():
    s = reload_settings()
    assert {"router", "light", "coder", "reasoner", "vision", "embed"} <= set(s.roles)
    assert s.warnings == []
    assert s.base_url_for("embed") == "http://embed.test"
    assert s.base_url_for("coder") == "http://ollama.test"


def test_every_profile_loads_without_warnings(monkeypatch):
    from tests.conftest import _config_dir
    for p in (_config_dir() / "profiles").glob("*.yaml"):
        monkeypatch.setenv("TWENTYONE_PROFILE", p.stem)
        s = reload_settings()
        assert s.profile == p.stem
        assert s.warnings == [], (p.stem, s.warnings)


def test_profile_overrides_roles(monkeypatch):
    monkeypatch.setenv("TWENTYONE_PROFILE", "8gb-16gb-ram")
    s = reload_settings()
    assert s.role("coder").model == "qwen3:8b"
    assert s.role("coder").temperature == 0.2          # inherited from models.yaml
    assert s.role("light").model == "qwen3:8b"


def test_unknown_profile_lists_available(monkeypatch):
    monkeypatch.setenv("TWENTYONE_PROFILE", "4gb-toaster")
    with pytest.raises(ConfigError, match="available"):
        reload_settings()


def test_bad_fallback_reference(tmp_path, monkeypatch):
    cfg = _copy_config(tmp_path, monkeypatch)
    _edit(cfg / "models.yaml", lambda d: d["fallbacks"].update(coder=["ghost"]))
    with pytest.raises(ConfigError, match="ghost"):
        load_settings()


def test_unknown_role_key_rejected(tmp_path, monkeypatch):
    cfg = _copy_config(tmp_path, monkeypatch)
    _edit(cfg / "models.yaml", lambda d: d["roles"]["coder"].update(num_ctxx=4096))
    with pytest.raises(ConfigError, match="num_ctxx"):
        load_settings()


def test_same_model_different_ctx_warns(tmp_path, monkeypatch):
    cfg = _copy_config(tmp_path, monkeypatch)
    _edit(cfg / "models.yaml", lambda d: d["roles"]["coder"].update(model="qwen3:8b", num_ctx=4096))
    s = load_settings()
    assert any("qwen3:8b" in w and "reloads" in w for w in s.warnings)


def test_env_only_changes_paths_and_endpoints(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://elsewhere:1")
    s = reload_settings()
    assert s.backend.base_url == "http://elsewhere:1"
    assert s.role("coder").model  # models still come from YAML


def test_deep_merge():
    assert deep_merge({"a": {"b": 1, "c": 2}}, {"a": {"c": 3}}) == {"a": {"b": 1, "c": 3}}
