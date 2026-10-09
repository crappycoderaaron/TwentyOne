# AUDIT - Phase 0, 2026-10-09 (on the user's machine)

## Environment (T0.1)
- GPU: NVIDIA GeForce RTX 4060, 8188 MiB (about 630 MiB used by the desktop at idle). Driver 615.71.09, CUDA 13.4.
- RAM 30 GiB + 8 GiB swap -> profile `8gb-32gb-ram` (already set in .env, matches the README rule).
- Disk: /home 390 GB free of 475 GB. Docker 29.8.1, Compose v5.5.1. Host OS Fedora 44 (kernel 7.2.6).
- .env: TWENTYONE_GPU=nvidia, APP_UID/GID=1000/1000 (= `id -u/-g`), APP_BIND=127.0.0.1.

## Overlay applied (T0.2)
- `git status` clean at start; tag `t1-baseline` exists (commit 5b4b441 "Apply v2 overlay").
- All 10 files listed in scripts/migrate-v2.sh are gone; no `.venv/` in the repo.
- `$COMPOSE config -q` passes (`docker compose -f docker-compose.yml -f docker-compose.nvidia.yml`).
- FINDINGS spot-check (5/5 present):
  F1 main.py:162 `llm.chat(decision.role, ...)` · F5 llm.py:59 `_gen_lock` · F7 ingest.py:57 `chunk_id()` ·
  F10 file_tool.py:45/74 `resolve()` + `create_file(overwrite=)` · F11 docker-compose.yml:10 `chromadb/chroma:1.5.9`.

## Repo map (T0.3)
- REPOMAP.md matches `ls app/src app/src/tools` (8 modules + 5 tools); no change needed.

## Baseline (T0.4)
- `scripts/test.sh`: 121 passed in 2.25 s (app image built cleanly).
- GPU gate `docker run --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi`: passes, RTX 4060 visible.
- Ollama log: `inference compute library=CUDA compute=8.9 ... total=7.7 GiB available=7.5 GiB`, so the GPU is used.
- Already pulled: qwen3-coder:30b (18 GB), qwen3:8b (5.2 GB), qwen3:4b-instruct-2507-q4_K_M (2.5 GB);
  nomic-embed-text on the CPU embed instance. Optional vision model qwen3-vl:4b-instruct is not pulled.
- Stack state: only the two Ollama containers are running (chromadb + app not up). Phase 1 brings them up.

## Surprises
- None blocking. The user already did START_HERE steps 1-8 (models pulled, profile set) before this session.

## Open questions for user
- Pull the optional vision model (qwen3-vl:4b-instruct, about 3 GB) in Phase 1, or skip vision for now?
