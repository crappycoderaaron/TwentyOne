# TwentyOne AI - agent rules
Read this whole file every session. Keep it short. State lives in files, never in chat memory.

## Mission
Bring TwentyOne v2 up on this machine and finish it per `docs/agent/TARGET.md`, one phase at a time from `docs/agent/PLAN.md`.
Current position is always in `docs/agent/STATE.md` - read it FIRST. Phase 1-4 code already exists (tasks marked [c]);
your job there is to run the on-hardware checks and fix only what a check shows broken. Why things are the way they are: REVIEW.md, DECISIONS.md.

## Hard rules
1. **Docker only.** Never install anything on the host: no pip/npm/apt/dnf/brew, no venv, no `curl | sh`.
   Run Python, tests and model pulls inside containers via `scripts/*.sh` or `$COMPOSE run --rm --no-deps app ...`.
   Allowed host tools: docker, docker compose, git, bash, curl, nvidia-smi, free, df, id, mkdir, sed, grep.
2. **Hardware:** RTX 4060, 8 GB VRAM. One large chat model resident at a time. Never assume more VRAM.
3. **One phase per session.** Finish -> `scripts/verify.sh <n>` -> commit -> update STATE.md -> STOP and report.
4. **Checkpoint before risky steps** (builds, pulls, big edits): write "doing X" into STATE.md first.
5. **Verify, don't claim.** A task is done only when its check passes. Show only the last ~20 lines of output.
6. **Ask the user before:** pulling a model > 5 GB, deleting data or Docker volumes, changing ports, `git push`, touching
   `rag/chroma`, `data/`, `cleaned/`, `workspace/` contents or `.env`.
7. **Config over code:** model names, context sizes, thresholds live in `config/*.yaml`, never hard-coded.
8. On any contradiction between the user's words and these files, ask; don't guess.

## Token discipline (user has a limited plan)
- Don't read whole large files: use `grep -n`, `sed -n 'a,bp'`, `wc -l`. Don't re-read files you just wrote.
- Pipe noisy output: `| tail -n 30`. Builds: `docker compose build --quiet`.
- Summaries/plans <= 10 lines. Small commits named `T<phase>.<n>: <what>`.
- When a phase ends or you suspect limits are near: update STATE.md, then say "Safe to /clear".

## Where things are
- Plan: `docs/agent/PLAN.md` · Target design: `TARGET.md` · Review of the kit: `REVIEW.md` · Fixed findings: `FINDINGS.md`
- Decisions: `DECISIONS.md` · Audit result: `AUDIT.md` (Phase 0) · Repo map: `REPOMAP.md` · Benchmarks: `BENCH.md` (T1.6)
- Compose: `source scripts/lib.sh` sets `$COMPOSE` from TWENTYONE_GPU (.env), e.g.
  `docker compose -f docker-compose.yml -f docker-compose.nvidia.yml`
- Scripts: `up.sh` start · `test.sh` unit tests · `pull-models.sh [--check|--yes role]` · `bench.sh` · `verify.sh <n>` · `clean-exports.sh`
