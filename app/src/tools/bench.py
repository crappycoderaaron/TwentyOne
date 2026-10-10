"""Benchmark each pulled role on this machine (T1.6). Prints Markdown to stdout, progress to stderr.

  python -m src.tools.bench > docs/agent/BENCH.md            (scripts/bench.sh does this for you)
  python -m src.tools.bench --roles light,coder --label "MAX_LOADED_MODELS=2"

Per role: cold load time, generation tokens/s (warm run), prompt tokens/s, and how much of the model sits
in VRAM (from /api/ps). Applies the D-005 gate: coder must sustain >= 8 tokens/s.
"""
from __future__ import annotations

import argparse
import platform
import sys
import time

from src import llm
from src.settings import get_settings

PROMPT = ("Write a Python function `merge_intervals(intervals)` that merges overlapping [start, end] pairs. "
          "Include a docstring and three short test cases.")
GATE_TPS = 8.0


def _err(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _unload_all(base: str) -> None:
    for m in llm.ps(base):
        name = m.get("name") or m.get("model")
        if name:
            llm.unload(name, base)
    for _ in range(30):
        if not llm.ps(base):
            return
        time.sleep(1)


def bench_role(role: str, max_tokens: int) -> dict:
    s = get_settings()
    base = s.base_url_for(role)
    _unload_all(base)
    msgs = [{"role": "user", "content": PROMPT}]
    t0 = time.monotonic()
    cold = llm.chat(role, msgs, max_tokens=max_tokens)
    cold_wall = time.monotonic() - t0
    warm = llm.chat(role, msgs, max_tokens=max_tokens)
    loaded = [m for m in llm.ps(base) if llm.normalize_model(m.get("name", "")) == llm.normalize_model(warm.model)]
    size = loaded[0].get("size", 0) if loaded else 0
    vram = loaded[0].get("size_vram", 0) if loaded else 0
    return {
        "role": role, "model": warm.model, "num_ctx": s.role(role).num_ctx,
        "cold_wall_s": round(cold_wall, 1), "load_s": cold.timings.get("load_s"),
        "tokens_per_s": warm.timings.get("tokens_per_s"), "prompt_tps": warm.timings.get("prompt_tokens_per_s"),
        "size_gb": round(size / 1e9, 1), "gpu_pct": round(100 * vram / size) if size else None,
        "fallback_from": warm.fallback_from,
    }


def bench_embed(n: int = 64) -> dict:
    texts = [f"search document number {i}: how to fix a module not found error in python" for i in range(n)]
    llm.embed(texts[:1])
    t0 = time.monotonic()
    llm.embed(texts)
    dt = time.monotonic() - t0
    return {"chunks": n, "seconds": round(dt, 2), "chunks_per_s": round(n / dt, 1) if dt else None}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roles", default="", help="comma-separated roles (default: every pulled chat role)")
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--label", default="", help="free text for this run, e.g. an env experiment")
    args = ap.parse_args(argv)
    s = get_settings()
    pulled = llm.tags(s.backend.base_url)
    wanted = [r.strip() for r in args.roles.split(",") if r.strip()] or s.chat_roles
    roles = [r for r in wanted if llm.normalize_model(s.role(r).model) in pulled]
    skipped = [r for r in wanted if r not in roles]

    rows = []
    for role in roles:
        _err(f"bench {role} ({s.role(role).model}) ...")
        try:
            rows.append(bench_role(role, args.max_tokens))
        except llm.LLMError as exc:
            rows.append({"role": role, "model": s.role(role).model, "error": str(exc)[:200]})
    _err("bench embed ...")
    try:
        emb = bench_embed()
    except llm.LLMError as exc:
        emb = {"error": str(exc)[:200]}

    print(f"# BENCH - {time.strftime('%Y-%m-%d %H:%M')}{' - ' + args.label if args.label else ''}")
    print(f"\nProfile `{s.profile}`; host `{platform.node()}`. Same prompt for every role, {args.max_tokens} "
          "max tokens; tokens/s from the warm (second) run.\n")
    print("| role | model | num_ctx | cold wall s | load s | gen tok/s | prompt tok/s | size GB | % in VRAM |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        if "error" in r:
            print(f"| {r['role']} | {r['model']} | - | - | - | ERROR: {r['error']} | | | |")
            continue
        print(f"| {r['role']} | {r['model']} | {r['num_ctx']} | {r['cold_wall_s']} | {r['load_s']} | "
              f"{r['tokens_per_s']} | {r['prompt_tps']} | {r['size_gb']} | {r['gpu_pct']} |")
    if skipped:
        print(f"\nNot pulled, skipped: {', '.join(skipped)}")
    print(f"\nEmbeddings (CPU instance): {emb}")
    coder = next((r for r in rows if r.get("role") == "coder" and "error" not in r), None)
    if coder is None:
        print("\nGate D-005: NOT EVALUATED (coder not benchmarked)")
    else:
        ok = (coder["tokens_per_s"] or 0) >= GATE_TPS
        print(f"\nGate D-005 (coder >= {GATE_TPS} tok/s): {'PASS' if ok else 'FAIL'} "
              f"({coder['tokens_per_s']} tok/s)")
        if not ok:
            print("Next: STOP and ask the user (fallback: llama-swap + llama-server with MoE expert offload).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
