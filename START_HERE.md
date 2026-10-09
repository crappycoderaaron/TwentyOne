# TwentyOne v2 - start here
This overlay = the agent kit (checked and corrected) + the Phase 1-4 code. What changed and why: `docs/agent/REVIEW.md`.
Everything runs in Docker. On the host you need only: NVIDIA driver, Docker + NVIDIA Container Toolkit, git.

## One-time migration (about 10 minutes, plus model downloads)
Run in the repo root (`cd ~/Doom/TwentyOne`):
1. Stop the old stack:  `docker compose -f docker-compose.yml -f docker-compose.nvidia.yml down --remove-orphans`
2. Safety net:
   ```bash
   git rev-parse --git-dir >/dev/null 2>&1 || git init -b main
   rm -rf .venv                      # Rider's host Python env; must not be committed (Docker-only project)
   git add -A && git commit -m "Before v2" ; git checkout -b agent/overhaul
   ```
3. Extract this zip into the repo root and overwrite when asked.
4. `bash scripts/migrate-v2.sh`  (removes models.py, the CUDA Dockerfiles, download_models.sh, ...)
5. Config for this machine: `[ -f .env ] && mv .env .env.old; cp .env.example .env`, then edit `.env`:
   `TWENTYONE_PROFILE` from `free -h` (>= 28 GB -> 8gb-32gb-ram, ~16 GB -> 8gb-16gb-ram), `APP_UID`/`APP_GID` from `id -u` / `id -g`.
6. Commit and tag the baseline the checks compare against:
   `git add -A && git commit -m "Apply v2 overlay" && git tag t1-baseline`
7. `scripts/test.sh`  -> expect `121 passed` (runs inside the app container; first build takes ~1 minute)
8. `scripts/pull-models.sh`  -> ~27 GB (coder 19, light 5.2, router 2.5, embed 0.3). It asks before the optional
   reasoner (~19 GB) and vision (~3.3 GB) models.
9. `scripts/up.sh`  -> starts everything and prints `{"status":"ok", ...}`
10. First answer: `curl -s -X POST localhost:7000/ask -H 'Content-Type: application/json' -d '{"question":"/fast say hi in three words"}'`
11. Open Claude Code in the repo and type `/t1-start` (Phase 0: hardware facts). Then `/t1-next` per phase.

## Daily loop with Claude Code
| Situation | What you type |
|---|---|
| Phase finished, you reviewed it | `/clear` then `/t1-next` |
| Rate limit hit / came back later | new session, `/t1-next` |
| Not sure where things are | `/t1-status` |
| About to hit the limit | `/t1-checkpoint` then `/clear` |
Every phase ends with the agent stopping and waiting for you. Nothing runs ahead without your review.

If slash commands don't show up, paste: "Read CLAUDE.md and docs/agent/STATE.md. Do the next unchecked tasks of the
current phase in docs/agent/PLAN.md, verify, commit, update STATE.md, then stop."

## If something fails
- `up.sh` says folders aren't writable -> `sudo chown -R $(id -u):$(id -g) workspace logs cleaned rag/coding_issues`
  (old root containers created them). Then rerun.
- `/ask` returns 503 "not pulled" -> `scripts/pull-models.sh`. The old `curl: (52) Empty reply` crash can't happen in v2:
  model loading lives in Ollama, and errors come back as JSON.
- GPU not used -> `docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi` must list the RTX 4060.
- Logs: `source scripts/lib.sh && $COMPOSE logs --tail=50 app` (or `ollama`, `chromadb`).
