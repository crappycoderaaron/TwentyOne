"""Pull the models the config needs, into the right Ollama instance (T1.4). Runs inside the app container.

  python -m src.tools.pull_models            # pull every `pull: now` model; ask about `pull: ask` ones
  python -m src.tools.pull_models --check    # report only; exit 1 if a `pull: now` model is missing
  python -m src.tools.pull_models --yes reasoner,vision   # also pull these `ask` roles without prompting
"""
from __future__ import annotations

import argparse
import sys

from src import llm
from src.settings import get_settings


def plan_pulls() -> list[dict]:
    """One entry per (instance, model) with the roles that use it."""
    s = get_settings()
    rows: dict[tuple[str, str], dict] = {}
    for name, role in s.roles.items():
        key = (s.base_url_for(name), llm.normalize_model(role.model))
        row = rows.setdefault(key, {"base": key[0], "model": role.model, "roles": [], "policy": "never"})
        row["roles"].append(name)
        rank = {"never": 0, "ask": 1, "now": 2}
        if rank[role.pull] > rank[row["policy"]]:
            row["policy"] = role.pull
    return list(rows.values())


def _progress_printer(model: str):
    shown: dict[str, int] = {}

    def show(ev: dict) -> None:
        total, done = ev.get("total"), ev.get("completed")
        if total and done is not None:
            pct = int(done * 100 / total)
            key = ev.get("digest", "")[-12:]
            if pct >= shown.get(key, -10) + 10 or pct == 100:
                shown[key] = pct
                print(f"  {model} {key} {pct:3d}% of {total / 1e9:.1f} GB", flush=True)
        elif ev.get("status"):
            print(f"  {model}: {ev['status']}", flush=True)
    return show


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only report; exit 1 if a `pull: now` model is missing")
    ap.add_argument("--yes", default="", help="comma-separated `ask` roles to pull without prompting")
    args = ap.parse_args(argv)
    approved = {r.strip() for r in args.yes.split(",") if r.strip()}

    s = get_settings()
    print(f"profile: {s.profile or '(none)'}")
    for w in s.warnings:
        print(f"WARNING: {w}")
    rows = plan_pulls()
    have: dict[str, set[str]] = {}
    missing_now = []
    for row in rows:
        if row["base"] not in have:
            have[row["base"]] = llm.tags(row["base"])
        row["present"] = llm.normalize_model(row["model"]) in have[row["base"]]
        mark = "ok     " if row["present"] else "MISSING"
        print(f"{mark} {row['model']:<36} roles={','.join(row['roles']):<22} pull={row['policy']:<5} {row['base']}")
        if not row["present"] and row["policy"] == "now":
            missing_now.append(row)
    if args.check:
        return 1 if missing_now else 0

    for row in rows:
        if row["present"] or row["policy"] == "never":
            continue
        if row["policy"] == "ask" and not approved.intersection(row["roles"]):
            if not sys.stdin.isatty():
                print(f"skip   {row['model']} (pull: ask; rerun with --yes {row['roles'][0]})")
                continue
            answer = input(f"Pull {row['model']} for {','.join(row['roles'])}? This can be several GB. [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                print(f"skip   {row['model']}")
                continue
        print(f"pull   {row['model']} -> {row['base']}")
        llm.pull(row["model"], row["base"], _progress_printer(row["model"]))
        print(f"done   {row['model']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
