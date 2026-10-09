# BENCH - 2026-10-09 01:44

Profile `8gb-32gb-ram`; host `8ffb836c9e02`. Same prompt for every role, 256 max tokens; tokens/s from the warm (second) run.

| role | model | num_ctx | cold wall s | load s | gen tok/s | prompt tok/s | size GB | % in VRAM |
|---|---|---|---|---|---|---|---|---|
| router | qwen3:4b-instruct-2507-q4_K_M | 2048 | 5.3 | 2.22 | 85.0 | 2926.5 | 2.7 | 100 |
| light | qwen3:8b | 8192 | 7.4 | 2.01 | 47.4 | 2080.0 | 5.6 | 100 |
| coder | qwen3-coder:30b | 16384 | 23.0 | 9.51 | 45.6 | 1595.4 | 19.7 | 33 |
| vision | qwen3-vl:4b-instruct | 8192 | 6.8 | 3.73 | 83.5 | 2904.1 | 3.7 | 100 |

Not pulled, skipped: reasoner

Embeddings (CPU instance): {'chunks': 64, 'seconds': 0.47, 'chunks_per_s': 136.4}

Gate D-005 (coder >= 8.0 tok/s): PASS (45.6 tok/s)

# BENCH - 2026-10-09 01:46 - MAX_LOADED_MODELS=2

Profile `8gb-32gb-ram`; host `f4562104d2bb`. Same prompt for every role, 256 max tokens; tokens/s from the warm (second) run.

| role | model | num_ctx | cold wall s | load s | gen tok/s | prompt tok/s | size GB | % in VRAM |
|---|---|---|---|---|---|---|---|---|
| router | qwen3:4b-instruct-2507-q4_K_M | 2048 | 29.5 | 14.52 | 85.4 | 2956.0 | 2.7 | 100 |
| light | qwen3:8b | 8192 | 15.8 | 5.3 | 48.3 | 2105.7 | 5.6 | 100 |
| coder | qwen3-coder:30b | 16384 | 17.7 | 4.46 | 46.0 | 1563.9 | 19.7 | 33 |
| vision | qwen3-vl:4b-instruct | 8192 | 6.8 | 3.74 | 84.8 | 2948.0 | 3.7 | 100 |

Not pulled, skipped: reasoner

Embeddings (CPU instance): {'chunks': 64, 'seconds': 0.48, 'chunks_per_s': 133.2}

Gate D-005 (coder >= 8.0 tok/s): PASS (46.0 tok/s)

## Router swap cost (T2.5) - 2026-10-09, OLLAMA_MAX_LOADED_MODELS=1
Measured with `POST /warm?role=` alternating coder <-> router, wall time, 5 runs:
coder load after router 4.6-5.7 s · router load after coder 2.8-3.4 s.
=> classifier ON costs about 8 s extra on every *ambiguous* prompt while the coder (or reasoner) is resident
(router load + reload of the big model). Rule-matched and override prompts pay nothing.

## Coder A/B + reasoner (D-010) - 2026-10-09, OLLAMA_MAX_LOADED_MODELS=1
Direct Ollama `/api/chat`, same merge_intervals prompt, num_ctx 16384, temp 0.2; cold run 256 tokens, warm run up to 1024 tokens.
RAM from `free -g` right after the cold load (30 GiB total; weights are mmapped, so they show as cache, not "used").

| model | role | think | cold wall s | load s | gen tok/s | prompt tok/s | size GB | VRAM GB | RAM used/cache/avail GB | code test |
|---|---|---|---|---|---|---|---|---|---|---|
| qwen3-coder:30b | coder (current) | off | 15.5-16.5 | 9.1-10.3 | 44.6-45.1 | 1555-1601 | 19.7 | 6.3-6.4 | 4-5 / 25 / 25 | pass |
| qwen3.6:35b-a3b-coding | coder candidate | off | 39.5 | 25.8 | 73.1 | 582 | 22.5 | 5.2 | 6 / 24 / 24 | pass |
| qwen3:30b | reasoner | on | 15.7 | 9.3 | 44.2 | 1682 | 19.7 | 6.3 | 4 / - / 25 | pass |

Code test = the model's own merge_intervals run on 3 inputs in the app container (all correct). Swap stayed 0-1 GB.
Candidate: +62% generation speed, but 2.5x slower cold load and ~2.7x slower prompt processing (matters for long RAG/file context).
