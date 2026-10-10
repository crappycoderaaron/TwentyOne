# Review of twentyone-agent-kit - 2026-10-07 (chat session)
Verdict: the plan is sound and worth following. 15 problems were found in the kit itself; all are fixed in this
overlay, which also contains the Phase 1-4 code (unit-tested off-machine). What's left needs your hardware.

## Keep (the kit got these right)
- Ollama in a container instead of in-process llama-cpp-python: no 15-20 min CUDA builds, no hand-tuned GPU layers,
  no silent native crashes like the `curl: (52) Empty reply` you hit. Correction from the earlier chat: Ollama in
  Docker DOES use the GPU on Linux/WSL2 with the NVIDIA Container Toolkit; "run it on the host" was wrong.
- Roles in config, one phase per session, the benchmark gate, structured output for the project builder.
- FINDINGS F1-F15: all confirmed in the reference code (bugs in code from the earlier chat). All fixed - see FINDINGS.md.

## Problems in the kit (all fixed here)
| ID | Sev | Problem | Fix |
|---|---|---|---|
| K1 | H | `OLLAMA_MAX_LOADED_MODELS=1` with embeddings on the same Ollama: every /ask evicts the 19 GB coder to load nomic-embed, then reloads it | second CPU-only `ollama-embed` service (D-011) |
| K2 | H | `qwen3:4b` and `qwen3-vl:4b` are thinking builds on ollama.com (checked today); `think:false` won't make a fast router | `qwen3:4b-instruct-2507-q4_K_M`, `qwen3-vl:4b-instruct` (D-008) |
| K3 | H | Chroma 1.x stores data in `/data`; compose mounted `/chroma/chroma`, so nothing reached the host and `down` lost memory. `/api/v1/heartbeat` is gone (the earlier debug step was wrong) | mount `./rag/chroma:/data`, pin 1.5.9 server + client (D-017) |
| K4 | H | START_HERE `git add -A` would commit Rider's `.venv/` (not ignored); repo may not be a git repo yet | full `.gitignore`, `git init` step, `rm -rf .venv` |
| K5 | M | Per-vendor app Dockerfiles kept, and `ollama` added only to the NVIDIA overlay would break AMD/CPU (`depends_on`) | one app image; overlays change only `ollama` (D-012) - this is also your Windows/AMD/CPU support |
| K6 | M | verify.sh: greps `qwen3-coder` (fails on the 16 GB profile), `HEAD~1` sees one commit, tests not in image, `logs/` not mounted | config-aware `--check`, `t1-baseline` tag, tests copied into image, `./logs` mounted, `--no-deps` |
| K7 | M | Ollama image has no curl, so a curl healthcheck never passes | `ollama list` healthcheck |
| K8 | M | Ambiguous routing with the classifier off had no defined result | `tie_break` in routing.yaml (D-016) |
| K9 | M | App wrote as root into `./workspace`: AI-made projects not editable in Rider without sudo | runs as `APP_UID`; `scripts/up.sh` creates folders first (D-014) |
| K10 | M | API on 0.0.0.0:7000 while it can write files | `127.0.0.1` by default, `APP_BIND` to change (D-014) |
| K11 | L | Profile chosen in committed models.yaml: every machine edits a shared file | `TWENTYONE_PROFILE` in `.env` (D-013) |
| K12 | L | Sending `think` to a model without thinking makes Ollama return 400 | only sent when set; auto-retry without it |
| K13 | L | No relevance cutoff: vague prompts pulled unrelated memory (your "starting fresh" answer) | `rag.max_distance` + `/memory/search` to tune it (D-015) |
| K14 | L | `.devcontainer` from the earlier chat was broken (file name, paths, `~/models` mount) | fixed |
| K15 | L | T5.3 only mentions `~/models`; old GGUFs also sit in Docker volume `twentyone_models` (16 GB) | T5.3 updated |

## Built here (Phases 1-4)
settings.py, llm.py, router.py, rag.py, ingest.py, tools/{file_tool, project_builder, pull_models, bench,
clean_conversations}.py, main.py, one Dockerfile, compose base + 3 overlays, scripts/{up, pull-models, bench, test,
verify, clean-exports, migrate-v2}.sh, config/{models, routing, rag, project, prompts}.yaml.

Tested off-machine: 121 unit tests (31-prompt routing table, fallbacks, one-generation lock, chunking without
loss, content-hash ids, path escapes incl. symlinks, plan/approve/resume). End-to-end run of the real app against a
real Chroma 1.5.9 server and an Ollama stand-in: ingest twice (idempotent), restart Chroma (data kept), /ask with and
without memory, /issue then retrieval, fallback, escape blocked, plan -> approve -> files written. `docker compose
config` passes for nvidia/amd/cpu; scripts pass shellcheck.

## NOT verified - needs your machine
Real Ollama + GPU: pulls, VRAM split, tokens/s and the D-005 gate, classifier swap cost, vision on a real screenshot,
the right `max_distance` for real nomic embeddings, Windows WSL2 and AMD overlays.
Version pins were the latest stable on 2026-10-07 (Ollama 0.35.1, Chroma 1.5.9).
