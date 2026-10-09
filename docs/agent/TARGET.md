# TARGET design (agree before changing; log changes in DECISIONS.md)

## Flow
User -> FastAPI `/ask` -> router (override > rules > optional small-model classifier) -> role -> llm.py -> Ollama -> model
Embed (separate CPU-only Ollama, D-011) + Chroma RAG feed context into the prompt. Only ONE large model is resident on the 8 GB GPU at a time.

## Roles (defaults live in config/models.yaml)
| role | default model | job | pull |
|---|---|---|---|
| router | qwen3:4b-instruct-2507-q4_K_M | classify ambiguous prompts (JSON out) | now |
| light | qwen3:8b | simple Q&A, summaries, formatting | now |
| coder | qwen3-coder:30b | coding, agent work, project builder | now |
| reasoner | qwen3:30b | architecture, long reasoning, non-code | ask (~19 GB) |
| vision | qwen3-vl:4b-instruct | screenshots/images | ask (~3.3 GB) |
| embed | nomic-embed-text | RAG embeddings (own CPU Ollama instance) | now |

## 8 GB budget notes (approximate — measure in T1.6)
- coder is ~19 GB on disk: the rest sits in system RAM, so RAM size decides speed. 32 GB RAM is comfortable; 16 GB is tight.
- KV cache for the 30B-A3B is roughly 0.1 MB/token at fp16 (about half with q8_0). 16K context ~ 1.5 GB fp16.
- Ollama truncates to a small default context unless `num_ctx` is set -> always send `num_ctx` per role.

## Ollama container env
OLLAMA_MAX_LOADED_MODELS=1, OLLAMA_NUM_PARALLEL=1, OLLAMA_KEEP_ALIVE=5m,
OLLAMA_FLASH_ATTENTION=1, OLLAMA_KV_CACHE_TYPE=q8_0. Publish 11434 on 127.0.0.1 only (debugging).
`ollama-embed`: no GPU, MAX_LOADED_MODELS=1, KEEP_ALIVE=-1, 127.0.0.1:11435. Healthchecks use `ollama list` (no curl in the image).

## API contract (existing endpoints keep working)
- `/ask` in: `{question, role?}` out: `{answer, role, requested_role, model, reason, fallback_from, context_found, sources, memory_error, timings}`
- `/ask-image`, `/ingest`, `/issue`, `/health`, `/create-file`, `/create-folder` unchanged in shape.
- new: `/warm?role=`, `/project/plan`, `GET /project/{id}`, `/project/{id}/approve`, `/project/{id}/resume`, `/models`,
  `GET /ingest/status`, `GET /memory/search?q=` (tune the relevance cutoff), `/health?deep=true`

## Config layers (later wins)
config/models.yaml -> config/profiles/<profile>.yaml -> env overrides for paths/ports, plus TWENTYONE_PROFILE (D-013).
Swapping a model = edit one line in models.yaml (or the profile), then `scripts/pull-models.sh`. No code change.

## Non-goals now
Voice, AMD/CPU overlays (keep files, don't break, don't test), cloud APIs, fine-tuning.
