"""Clean ChatGPT and Claude exports into Q/A pairs. Runs inside the app container (no host Python).

  python -m src.tools.clean_conversations
Reads every *.json in DATA_DIR (./data), auto-detects the format per file,
writes CLEANED_DIR/cleaned_conversations.json (./cleaned). Then run /ingest.
"""
from __future__ import annotations

import json
import re
import sys

from src.settings import get_settings

JUNK = [re.compile(p, re.IGNORECASE) for p in (
    r"^test(ing)?$", r"^hi$", r"^hello$", r"^hey$", r"^asdf+$", r"^\.+$", r"^\?+$", r"^ok(ay)?$")]


def is_junk(text: str) -> bool:
    t = text.strip()
    return not t or any(p.match(t) for p in JUNK)


def _parts_text(parts) -> str:
    out = []
    for p in parts or []:
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, dict) and isinstance(p.get("text"), str):
            out.append(p["text"])
    return "\n".join(out).strip()


def chatgpt_turns(conv: dict) -> list[tuple]:
    turns = []
    for node in (conv.get("mapping") or {}).values():
        msg = (node or {}).get("message")
        if not msg:
            continue
        role = (msg.get("author") or {}).get("role")
        content = msg.get("content") or {}
        if role not in ("user", "assistant") or content.get("content_type") != "text":
            continue
        text = _parts_text(content.get("parts"))
        if text:
            turns.append((msg.get("create_time") or 0, role, text))
    return sorted(turns, key=lambda t: t[0])


def claude_turns(conv: dict) -> list[tuple]:
    turns = []
    for i, msg in enumerate(conv.get("chat_messages") or []):
        role = {"human": "user", "assistant": "assistant"}.get(msg.get("sender"))
        if not role:
            continue
        text = (msg.get("text") or "").strip() or _parts_text(msg.get("content"))
        if text:
            turns.append((i, role, text))
    return turns


def pairs_from(turns: list[tuple]) -> list[dict]:
    pairs, pending = [], None
    for _, role, text in turns:
        if is_junk(text):
            continue
        if role == "user":
            pending = text
        elif pending:
            pairs.append({"user": pending, "assistant": text})
            pending = None
    return pairs


def main() -> int:
    s = get_settings()
    files = sorted(s.paths.data_dir.glob("*.json"))
    if not files:
        print(f"no .json exports in {s.paths.data_dir} (put renamed exports in ./data)")
        return 1
    all_pairs, seen = [], set()
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"skip {f.name}: {exc}")
            continue
        if not isinstance(data, list):
            print(f"skip {f.name}: not a list of conversations")
            continue
        count = 0
        for conv in data:
            turns = chatgpt_turns(conv) if "mapping" in conv else claude_turns(conv) if "chat_messages" in conv else []
            for p in pairs_from(turns):
                key = (p["user"].strip().lower(), p["assistant"].strip().lower())
                if key not in seen:
                    seen.add(key)
                    all_pairs.append(p)
                    count += 1
        print(f"{f.name}: {count} new pairs")
    s.paths.cleaned_dir.mkdir(parents=True, exist_ok=True)
    out = s.paths.cleaned_dir / "cleaned_conversations.json"
    out.write_text(json.dumps(all_pairs, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"total {len(all_pairs)} pairs -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
