# TwentyOne - hardware
Interim version. Phase 5 (T5.1) replaces the estimates below with numbers measured on an RTX 4060 8 GB (docs/agent/BENCH.md).

## How memory is used
Ollama keeps one chat model loaded at a time. Whatever doesn't fit in VRAM runs from system RAM, so for the 19 GB MoE
models **system RAM decides whether they work at all**, and VRAM decides how fast. Embeddings run on the CPU in their
own small container and never take VRAM.

| Model (role) | Download | Notes |
|---|---|---|
| nomic-embed-text (embed) | 0.3 GB | CPU, always loaded |
| qwen3:4b-instruct-2507 (router) | 2.5 GB | fits in 8 GB VRAM |
| qwen3:8b (light) | 5.2 GB | fits in 8 GB VRAM |
| qwen3-vl:4b-instruct (vision) | 3.3 GB | optional |
| qwen3-coder:30b (coder) | ~19 GB | MoE, ~3.3B active per token: usable with 8 GB VRAM + 32 GB RAM |
| qwen3:30b (reasoner) | ~19 GB | optional, same shape as the coder |

## Pick a profile (`TWENTYONE_PROFILE` in .env)
| Machine | Profile | What you get |
|---|---|---|
| 8 GB VRAM, >= 32 GB RAM (e.g. RTX 4060/3060 Ti/3070) | `8gb-32gb-ram` | full plan: 30B MoE coder |
| 8 GB VRAM, ~16 GB RAM | `8gb-16gb-ram` | 8B models for every role |
| 12-24 GB VRAM (RTX 3060 12 GB, 4070, 3090, 4090; RX 7800 XT) | `8gb-32gb-ram` | same models, more layers on the GPU, faster |
| No GPU | `8gb-16gb-ram` + `TWENTYONE_GPU=cpu` | works, slowly |

The project builder benefits most from the 30B coder. Measured speeds will be added after the benchmark.
