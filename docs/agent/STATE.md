# STATE - single source of truth. Update after every task. Keep under 40 lines.
Updated: 2026-10-09 (Phase 3 session)
Phase: 2 - done (abfed99). Next: coder A/B bench, then Phase 3
Last completed: Phase 2 (T2.1-T2.5), verify.sh 2 ALL PASS
In progress: -
Next action: user reviews branch agent/phase2-review (pushed, 5 commits over master) and merges; then adds exports to data/ -> Phase 3 (T3.1b, T3.2b)
Blockers: -
Hardware: RTX 4060 8188 MiB VRAM (634 used idle). RAM: 30 GiB (+8 GiB swap). Disk /home 390 GB free of 475. Docker 29.8.1, Compose v5.5.1. Running: twentyone_ollama, twentyone_ollama_embed (0.35.1, healthy)
Active hardware profile: 8gb-32gb-ram (already set in .env by user; matches 30 GiB RAM). APP_UID/GID 1000/1000, APP_BIND 127.0.0.1
GPU overlay: nvidia (TWENTYONE_GPU in .env)
Backend: Ollama 0.35.1 in Docker (chat on GPU instance, embeddings on CPU instance). Fallback: llama-swap + llama-server (only if the T1.6 gate fails)
Open questions for user: pull reasoner qwen3:30b? try qwen3.6:35b-a3b-coding (24 GB) as coder? what does "enterprise level" mean (models vs features)?

## Log (newest first)
- 2026-10-09 D-010 A/B: re-pulled qwen3.6:35b-a3b-coding (lost in shutdown); candidate 73 tok/s vs coder 45, load 26 s vs 10 s; reasoner qwen3:30b 44 tok/s. Results in BENCH.md.
- 2026-10-09 Phase 2: swap cost measured (~8 s), classifier enabled by user and seen working; verify 2 ALL PASS.
- 2026-10-09 Phase 1: vision pulled, stack up, bench: coder 45.6 tok/s (33% VRAM), light 47, router 85, vision 84; D-005 gate PASS; MAX_LOADED_MODELS=2 no gain -> keep 1. Removed stale v1 .pyc caches (failed llama-cpp check).
- 2026-10-09 Phase 0 on hardware: env recorded, overlay confirmed, 121 tests pass, GPU gate pass, models already pulled, D-010 survey written.
- 2026-10-07 chat review: kit checked, 15 kit problems fixed (REVIEW.md), Phase 1-4 code + 121 tests delivered; nothing run on the user's machine yet.
- 2026-10-07 kit created by Claude chat session; nothing executed yet.
