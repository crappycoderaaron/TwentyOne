# STATE - single source of truth. Update after every task. Keep under 40 lines.
Updated: 2026-10-09 (Phase 0 session)
Phase: 0 - done; Phase 1 waiting for user review
Last completed: Phase 0 (T0.1-T0.5), verify.sh 0 passed. Phases 1-4 code still [c]
In progress: -
Next action: user reads AUDIT.md + DECISIONS D-010, answers questions, then /t1-next (Phase 1)
Blockers: -
Hardware: RTX 4060 8188 MiB VRAM (634 used idle). RAM: 30 GiB (+8 GiB swap). Disk /home 390 GB free of 475. Docker 29.8.1, Compose v5.5.1. Running: twentyone_ollama, twentyone_ollama_embed (0.35.1, healthy)
Active hardware profile: 8gb-32gb-ram (already set in .env by user; matches 30 GiB RAM). APP_UID/GID 1000/1000, APP_BIND 127.0.0.1
GPU overlay: nvidia (TWENTYONE_GPU in .env)
Backend: Ollama 0.35.1 in Docker (chat on GPU instance, embeddings on CPU instance). Fallback: llama-swap + llama-server (only if the T1.6 gate fails)
Open questions for user: (1) pull vision qwen3-vl:4b-instruct (~3 GB) or skip? (2) add D-010 candidates to the T1.6 bench?

## Log (newest first)
- 2026-10-09 Phase 0 on hardware: env recorded, overlay confirmed, 121 tests pass, GPU gate pass, models already pulled, D-010 survey written.
- 2026-10-07 chat review: kit checked, 15 kit problems fixed (REVIEW.md), Phase 1-4 code + 121 tests delivered; nothing run on the user's machine yet.
- 2026-10-07 kit created by Claude chat session; nothing executed yet.
