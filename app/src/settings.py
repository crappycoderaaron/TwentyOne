"""Load and validate config/*.yaml.

Layers (later wins): config/models.yaml -> config/profiles/<profile>.yaml -> env.
Env vars are only for paths, endpoints and the per-machine profile name (D-013).
"""
from __future__ import annotations

import copy
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal, Union

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger("twentyone.settings")

KeepAlive = Union[str, int]


class ConfigError(RuntimeError):
    """Raised when config files are missing or invalid."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Backend(_Strict):
    type: Literal["ollama"] = "ollama"
    base_url: str
    embed_base_url: str | None = None
    connect_timeout_s: float = 10
    request_timeout_s: float = 600
    queue_timeout_s: float = 900
    keep_alive: KeepAlive = "5m"


class Role(_Strict):
    model: str
    num_ctx: int | None = Field(default=None, gt=0)
    temperature: float | None = Field(default=None, ge=0)
    think: bool | None = None
    keep_alive: KeepAlive | None = None
    num_gpu: int | None = None
    pull: Literal["now", "ask", "never"] = "now"
    prefix_query: str = ""
    prefix_document: str = ""
    batch_size: int = Field(default=32, gt=0)


class Rule(_Strict):
    match: str = Field(min_length=1)
    weight: int = 1


class Thresholds(_Strict):
    min_score: int = 2
    margin: int = 1
    long_prompt_chars: int = 1500
    long_prompt_bonus: dict[str, int] = Field(default_factory=lambda: {"coder": 1})


class Classifier(_Strict):
    enabled: bool = False
    only_when_ambiguous: bool = True
    timeout_s: float = 8


class Routing(_Strict):
    default_role: str
    image_role: str = "vision"
    log_file: str = "routing.jsonl"
    overrides: dict[str, str] = Field(default_factory=dict)
    rules: dict[str, list[Rule]] = Field(default_factory=dict)
    thresholds: Thresholds = Field(default_factory=Thresholds)
    tie_break: list[str] = Field(default_factory=lambda: ["coder", "reasoner", "light"])
    classifier: Classifier = Field(default_factory=Classifier)


class Rag(_Strict):
    collections: dict[str, str]
    distance: Literal["cosine", "l2", "ip"] = "cosine"
    top_k: int = Field(default=3, gt=0)
    max_distance: float = 0.55
    max_context_chars: int = 6000
    chunk_words: int = Field(default=120, gt=0)
    chunk_overlap: int = Field(default=20, ge=0)
    max_chunk_chars: int = Field(default=1500, gt=0)
    prune_stale: bool = True


class Project(_Strict):
    role: str = "coder"
    max_files: int = Field(default=25, gt=0)
    max_file_chars: int = Field(default=40000, gt=0)
    max_attempts: int = Field(default=3, gt=0)
    file_num_predict: int = Field(default=6144, gt=0)
    context_chars: int = 6000
    plans_dir: str = ".plans"


class Prompts(_Strict):
    system: str
    rag_header: str
    role_hints: dict[str, str] = Field(default_factory=dict)


class Paths(BaseModel):
    config_dir: Path
    workspace_dir: Path
    log_dir: Path
    data_dir: Path
    cleaned_dir: Path
    documents_dir: Path
    issues_file: Path


class Settings(BaseModel):
    backend: Backend
    profile: str | None
    roles: dict[str, Role]
    fallbacks: dict[str, list[str]]
    routing: Routing
    rag: Rag
    project: Project
    prompts: Prompts
    paths: Paths
    chroma_host: str
    chroma_port: int
    warnings: list[str] = Field(default_factory=list)

    def role(self, name: str) -> Role:
        try:
            return self.roles[name]
        except KeyError as exc:
            raise ConfigError(f"unknown role '{name}' (known: {', '.join(sorted(self.roles))})") from exc

    def base_url_for(self, role_name: str) -> str:
        if role_name == "embed" and self.backend.embed_base_url:
            return self.backend.embed_base_url
        return self.backend.base_url

    @property
    def chat_roles(self) -> list[str]:
        return [r for r in self.roles if r != "embed"]


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"missing config file: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping at the top level")
    return data


def deep_merge(base: dict, override: dict) -> dict:
    """Return base updated recursively with override (override wins)."""
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _check_references(s: Settings) -> list[str]:
    """Validate cross-file role references. Returns non-fatal warnings; raises on errors."""
    known = set(s.roles)
    errors: list[str] = []

    def need(role: str, where: str) -> None:
        if role not in known:
            errors.append(f"{where} refers to unknown role '{role}'")

    if "embed" not in known:
        errors.append("roles must include 'embed'")
    for role, chain in s.fallbacks.items():
        need(role, "fallbacks key")
        for r in chain:
            need(r, f"fallbacks[{role}]")
    need(s.routing.default_role, "routing.default_role")
    need(s.routing.image_role, "routing.image_role")
    for prefix, role in s.routing.overrides.items():
        need(role, f"routing.overrides[{prefix}]")
    for role in s.routing.rules:
        need(role, "routing.rules")
    for role in s.routing.tie_break:
        need(role, "routing.tie_break")
    for role in s.routing.thresholds.long_prompt_bonus:
        need(role, "routing.thresholds.long_prompt_bonus")
    need(s.project.role, "project.role")
    if s.routing.classifier.enabled:
        need("router", "routing.classifier (needs a 'router' role)")
    if s.rag.chunk_overlap >= s.rag.chunk_words:
        errors.append("rag.chunk_overlap must be smaller than rag.chunk_words")
    for kind in ("conversations", "documents", "coding_issues"):
        if kind not in s.rag.collections:
            errors.append(f"rag.collections must define '{kind}'")
    if errors:
        raise ConfigError("; ".join(errors))

    warnings: list[str] = []
    by_model: dict[str, set] = {}
    for name, role in s.roles.items():
        if name == "embed":
            continue
        by_model.setdefault(role.model, set()).add(role.num_ctx)
    for model, ctxs in by_model.items():
        if len(ctxs) > 1:
            warnings.append(
                f"model '{model}' is used by several roles with different num_ctx {sorted(map(str, ctxs))}: "
                "Ollama reloads it on every switch between those roles"
            )
    return warnings


def load_settings(config_dir: str | Path | None = None) -> Settings:
    cfg = Path(config_dir or _env("CONFIG_DIR", "/app/config"))
    models = _read_yaml(cfg / "models.yaml")
    profile = _env("TWENTYONE_PROFILE", str(models.get("profile") or "")) or None
    if profile:
        profile_file = cfg / "profiles" / f"{profile}.yaml"
        if not profile_file.is_file():
            available = sorted(p.stem for p in (cfg / "profiles").glob("*.yaml"))
            raise ConfigError(f"profile '{profile}' not found; available: {', '.join(available) or 'none'}")
        models = deep_merge(models, _read_yaml(profile_file))
    models.pop("profile", None)

    backend = dict(models.get("backend") or {})
    backend["base_url"] = _env("OLLAMA_URL", backend.get("base_url", "http://ollama:11434"))
    embed_url = os.environ.get("OLLAMA_EMBED_URL", "").strip()
    if embed_url:
        backend["embed_base_url"] = embed_url

    workspace = Path(_env("WORKSPACE_DIR", "/app/workspace"))
    paths = Paths(
        config_dir=cfg,
        workspace_dir=workspace,
        log_dir=Path(_env("LOG_DIR", "/app/logs")),
        data_dir=Path(_env("DATA_DIR", "/app/data")),
        cleaned_dir=Path(_env("CLEANED_DIR", "/app/cleaned")),
        documents_dir=Path(_env("DOCUMENTS_DIR", "/app/rag/documents")),
        issues_file=Path(_env("ISSUES_FILE", "/app/rag/coding_issues/log.jsonl")),
    )
    try:
        s = Settings(
            backend=backend,
            profile=profile,
            roles=models.get("roles") or {},
            fallbacks=models.get("fallbacks") or {},
            routing=_read_yaml(cfg / "routing.yaml"),
            rag=_read_yaml(cfg / "rag.yaml"),
            project=_read_yaml(cfg / "project.yaml"),
            prompts=_read_yaml(cfg / "prompts.yaml"),
            paths=paths,
            chroma_host=_env("CHROMA_HOST", "chromadb"),
            chroma_port=int(_env("CHROMA_PORT", "8000")),
        )
    except ValidationError as exc:
        raise ConfigError(f"invalid config in {cfg}: {exc}") from exc
    s.warnings = _check_references(s)
    for w in s.warnings:
        log.warning(w)
    return s


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
