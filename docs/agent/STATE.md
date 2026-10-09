# STATE - single source of truth. Update after every task. Keep under 40 lines.
Updated: 2026-10-09 (Phase 0 session)
Phase: 1 - done; Phase 2 waiting for user review
Last completed: Phase 1 (T1.1-T1.6), verify.sh 1 ALL PASS. Phases 2-4 code still [c]
In progress: -
Next action: user decides on D-010 upgrades (reasoner qwen3:30b ~19 GB not pulled -> falls back to coder), then /t1-next (Phase 2)
Blockers: -
Hardware: RTX 4060 8188 MiB VRAM (634 used idle). RAM: 30 GiB (+8 GiB swap). Disk /home 390 GB free of 475. Docker 29.8.1, Compose v5.5.1. Running: twentyone_ollama, twentyone_ollama_embed (0.35.1, healthy)
Active hardware profile: 8gb-32gb-ram (already set in .env by user; matches 30 GiB RAM). APP_UID/GID 1000/1000, APP_BIND 127.0.0.1
GPU overlay: nvidia (TWENTYONE_GPU in .env)
Backend: Ollama 0.35.1 in Docker (chat on GPU instance, embeddings on CPU instance). Fallback: llama-swap + llama-server (only if the T1.6 gate fails)
Open questions for user: pull reasoner qwen3:30b? try qwen3.6:35b-a3b-coding (24 GB) as coder? what does "enterprise level" mean (models vs features)?

## Log (newest first)
- 2026-10-09 Phase 1: vision pulled, stack up, bench: coder 45.6 tok/s (33% VRAM), light 47, router 85, vision 84; D-005 gate PASS; MAX_LOADED_MODELS=2 no gain -> keep 1. Removed stale v1 .pyc caches (failed llama-cpp check).
- 2026-10-09 Phase 0 on hardware: env recorded, overlay confirmed, 121 tests pass, GPU gate pass, models already pulled, D-010 survey written.
- 2026-10-07 chat review: kit checked, 15 kit problems fixed (REVIEW.md), Phase 1-4 code + 121 tests delivered; nothing run on the user's machine yet.
- 2026-10-07 kit created by Claude chat session; nothing executed yet.
