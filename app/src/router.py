"""Decide which ROLE answers a prompt.

Order: explicit `role` field > prefix override (/fast /code /deep) > image > weighted rule score
> optional small-model classifier (only inside the ambiguous band) > tie-break order.
Every decision is appended to LOG_DIR/routing.jsonl.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import asdict, dataclass, field

from src.settings import ConfigError, get_settings

log = logging.getLogger("twentyone.router")
_log_lock = threading.Lock()


@dataclass
class Decision:
    role: str
    reason: str
    prompt: str                      # prompt with any override prefix removed
    scores: dict = field(default_factory=dict)
    matched: dict = field(default_factory=dict)


def score(prompt: str) -> tuple[dict[str, int], dict[str, list[str]]]:
    """Sum rule weights per role. Each rule counts once, case-insensitive substring match."""
    s = get_settings().routing
    text = prompt.lower()
    scores: dict[str, int] = {}
    matched: dict[str, list[str]] = {}
    for role, rules in s.rules.items():
        hits = [r for r in rules if r.match.lower() in text]
        if hits:
            scores[role] = sum(r.weight for r in hits)
            matched[role] = [r.match for r in hits]
    if len(prompt) > s.thresholds.long_prompt_chars:
        for role, bonus in s.thresholds.long_prompt_bonus.items():
            if scores.get(role, 0) > 0:
                scores[role] += bonus
    return scores, matched


def _strip_override(prompt: str) -> tuple[str | None, str, str]:
    """Return (role, prefix, remaining prompt) if the prompt starts with an override prefix."""
    s = get_settings().routing
    stripped = prompt.lstrip()
    low = stripped.lower()
    for prefix in sorted(s.overrides, key=len, reverse=True):
        p = prefix.lower()
        if low == p or low.startswith(p + " ") or low.startswith(p + "\n"):
            return s.overrides[prefix], prefix, stripped[len(prefix):].lstrip()
    return None, "", prompt


def _classify(prompt: str, candidates: list[str]) -> str | None:
    """Ask the small `router` model to choose among candidates. Any failure returns None."""
    from src import llm  # local import keeps router tests free of HTTP

    s = get_settings()
    schema = {"type": "object", "properties": {"role": {"type": "string", "enum": candidates}}, "required": ["role"]}
    guide = {
        "coder": "writing, fixing, explaining or reviewing code; errors and stack traces; build/devops",
        "reasoner": "architecture, design decisions, trade-offs, long multi-step reasoning without code",
        "light": "quick facts, definitions, summaries, rewriting text, casual questions",
    }
    lines = "\n".join(f"- {c}: {guide.get(c, c)}" for c in candidates)
    messages = [
        {"role": "system", "content": f"Pick the single best role for the user's request.\n{lines}\nReply as JSON."},
        {"role": "user", "content": prompt[:4000]},
    ]
    try:
        out = llm.chat("router", messages, format=schema, timeout=s.routing.classifier.timeout_s, max_tokens=20)
        role = json.loads(out.text).get("role")
        return role if role in candidates else None
    except Exception as exc:  # classifier is optional: never fail the request because of it
        log.warning("classifier failed, using tie-break: %s", exc)
        return None


def decide(prompt: str, *, has_image: bool = False, role: str | None = None,
           use_classifier: bool = True) -> Decision:
    s = get_settings()
    r = s.routing
    if role:
        if role not in s.roles:
            raise ConfigError(f"unknown role '{role}' (known: {', '.join(sorted(s.roles))})")
        d = Decision(role=role, reason="role field", prompt=prompt)
        return _log(d)

    override, prefix, rest = _strip_override(prompt)
    if override:
        return _log(Decision(role=override, reason=f"override {prefix}", prompt=rest))

    if has_image:
        return _log(Decision(role=r.image_role, reason="image attached", prompt=prompt))

    scores, matched = score(prompt)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_role, best = ranked[0] if ranked else (r.default_role, 0)
    if best < r.thresholds.min_score:
        return _log(Decision(role=r.default_role, reason=f"no rule reached min_score {r.thresholds.min_score}",
                             prompt=prompt, scores=scores, matched=matched))
    second = ranked[1][1] if len(ranked) > 1 else 0
    if best - second >= r.thresholds.margin:
        return _log(Decision(role=best_role, reason=f"rules: {', '.join(matched.get(best_role, []))}",
                             prompt=prompt, scores=scores, matched=matched))

    tied = [role_ for role_, sc in ranked if best - sc < r.thresholds.margin]
    if use_classifier and r.classifier.enabled:
        picked = _classify(prompt, tied)
        if picked:
            return _log(Decision(role=picked, reason=f"classifier among {tied}", prompt=prompt,
                                 scores=scores, matched=matched))
    order = {name: i for i, name in enumerate(r.tie_break)}
    picked = sorted(tied, key=lambda x: order.get(x, len(order)))[0]
    return _log(Decision(role=picked, reason=f"tie-break among {tied}", prompt=prompt,
                         scores=scores, matched=matched))


def _log(d: Decision) -> Decision:
    s = get_settings()
    record = {"ts": round(time.time(), 3), **asdict(d)}
    record["prompt"] = d.prompt[:200]
    try:
        s.paths.log_dir.mkdir(parents=True, exist_ok=True)
        with _log_lock, (s.paths.log_dir / s.routing.log_file).open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:  # a read-only or root-owned ./logs must not break answering
        log.warning("could not write routing log: %s", exc)
    return d
