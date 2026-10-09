# PLAN - tick boxes as you go. One phase per session. Commit message: `T<phase>.<n>: ...`
Legend: [ ] todo · [c] code delivered + unit-tested off-machine (REVIEW.md) - only its on-hardware check is left · [x] done.
Rule: a phase is done only when `scripts/verify.sh <phase>` prints no FAIL. Then STOP for user review.
Do not rewrite [c] code to "improve" it; change it only when a check on this machine shows it broken.

## Phase 0 - Bring-up facts (change only docs/agent/*)
- [ ] T0.1 Record env into STATE.md: `nvidia-smi --query-gpu=name,memory.total --format=csv`, `free -h`, `df -h .`,
      `docker --version`, `docker compose version`, running containers. Pick the profile (config/profiles/README.md)
      and ASK the user to set TWENTYONE_PROFILE in .env (rule 6: never edit .env yourself).
- [ ] T0.2 Confirm the v2 overlay is applied: `git status` clean, none of the files in scripts/migrate-v2.sh still
      exist, `$COMPOSE config -q` passes, `t1-baseline` tag exists. Spot-check 5 FINDINGS rows with `grep -n`.
      Write AUDIT.md (<= 40 lines).
- [ ] T0.3 REPOMAP.md is shipped: check it against `ls app/src app/src/tools`; fix only if it's wrong.
- [ ] T0.4 Baseline: `scripts/test.sh` (expect all pass) and the GPU gate
      `docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi`. 5 lines in AUDIT.md.
- [ ] T0.5 List newer coder/general/vision model families in the Ollama library with sizes. Append options to
      DECISIONS.md under D-010. Do not switch anything.
Exit: user reads AUDIT.md and answers open questions.

## Phase 1 - Backend + modular config
- [c] T1.1 `ollama` (GPU via overlay) + `ollama-embed` (CPU) services, pinned 0.35.1, healthchecks, 127.0.0.1 ports.
- [c] T1.2 config/*.yaml mounted read-only at /app/config; `src/settings.py` validates and merges the profile.
- [c] T1.3 `src/llm.py`: role options, fallbacks, one-generation lock + queue timeout, timings.
- [c] T1.4 `scripts/pull-models.sh` (+ `--check`). ASK the user before running it (coder is ~19 GB).
- [c] T1.5 llama-cpp-python and models.py removed; one plain-Python Dockerfile; Chroma server/client pinned 1.5.9.
- [ ] T1.6 `scripts/bench.sh` -> docs/agent/BENCH.md. Then the experiment:
      `OLLAMA_MAX_LOADED_MODELS=2 $COMPOSE up -d ollama && scripts/bench.sh --label "MAX_LOADED_MODELS=2"`.
      Apply the gate in D-005; if it fails, STOP and propose the fallback to the user.
Check: `scripts/verify.sh 1`

## Phase 2 - Router
- [c] T2.1 `src/router.py` (override > image > rules > classifier > tie_break), logs/routing.jsonl.
- [c] T2.2 `/ask` uses the chosen role; returns role, model, reason, fallback_from, sources, timings.
- [c] T2.3 tests/test_router.py: 31-prompt table.
- [c] T2.4 `/warm?role=`; generation queue with timeout (HTTP 503 when busy).
- [ ] T2.5 From BENCH.md, report the router-model swap cost and ASK whether to set `classifier.enabled: true`.
Check: `scripts/verify.sh 2`

## Phase 3 - Memory and files
- [c] T3.1 Ingest v2: content-hash ids, per-chunk records, hard split, nomic prefixes, batches, `*_v2` collections.
- [ ] T3.1b Fill memory: `scripts/clean-exports.sh` if exports are in ./data, then `curl -X POST "$API/ingest?background=true"`.
      Tune `rag.max_distance` with `GET /memory/search?q=...` on 5 real questions; record the value in D-015.
- [c] T3.2 Vision through Ollama `/api/chat` images.
- [ ] T3.2b ASK to pull the vision model, then test `/ask-image` with a real screenshot; note the answer quality.
- [c] T3.3 file_tool: `is_relative_to`, symlink rejection, no overwrite unless `overwrite=true`.
- [c] T3.4 `.model_dump()`; `/issue` indexes only the new entry in the background.
Check: `scripts/verify.sh 3`

## Phase 4 - Project builder (two-pass, resumable)
- [c] T4.1 `POST /project/plan` -> schema-constrained plan in workspace/.plans/<id>.json.
- [c] T4.2 `POST /project/{id}/approve` (optional `files`/`remove` edits) -> one file per call; `/resume`.
- [c] T4.3 Schema validation, <= 2 retries, `max_files` cap (config/project.yaml).
- [c] T4.4 `/create-project` alias (plan only unless `auto_approve=true`).
- [ ] T4.5 Build one real small project with the coder model; record time per file and quality in BENCH.md.
Check: `scripts/verify.sh 4`

## Phase 5 - Docs and cleanup
- [ ] T5.1 Rewrite HARDWARE.md with MEASURED numbers from BENCH.md for the RTX 4060 8 GB.
- [c] T5.2 README quick start is Docker-only (delivered); update it with anything Phases 1-4 changed.
- [ ] T5.3 ASK the user, then remove leftovers: Docker volume `twentyone_models` (old GGUFs, ~16 GB), `~/models`,
      the old CUDA `twentyone-app` image layers (`docker image prune`). Regenerate REPOMAP.md; run verify 1-4.
Check: `scripts/verify.sh 5`

## Later (not in scope now)
Voice: Whisper large-v3 + Kokoro/Piper as separate containers. Qwen3-VL 8B vision. llama-swap if the gate fails.
