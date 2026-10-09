# STATE - single source of truth. Update after every task. Keep under 40 lines.
Updated: 2026-10-07 (v2 overlay from chat review)
Phase: 0 - not started
Last completed: Phases 1-4 code delivered and unit-tested off-machine (see REVIEW.md); tasks marked [c] in PLAN.md
In progress: -
Next action: user follows START_HERE.md, then runs /t1-start
Blockers: -
Hardware: RTX 4060 8 GB VRAM (user-confirmed). RAM: UNKNOWN -> measure in T0.1. Disk free: UNKNOWN.
Active hardware profile: unset (TWENTYONE_PROFILE in .env, chosen in T0.1)
GPU overlay: nvidia (TWENTYONE_GPU in .env)
Backend: Ollama 0.35.1 in Docker (chat on GPU instance, embeddings on CPU instance). Fallback: llama-swap + llama-server (only if the T1.6 gate fails)
Open questions for user: -

## Log (newest first)
- 2026-10-07 chat review: kit checked, 15 kit problems fixed (REVIEW.md), Phase 1-4 code + 121 tests delivered; nothing run on the user's machine yet.
- 2026-10-07 kit created by Claude chat session; nothing executed yet.
