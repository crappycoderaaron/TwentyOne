# DECISIONS - append only. Format: ID, date, decision, why, status (proposed/accepted/superseded).

- D-001 2026-10-07 ACCEPTED Hardware = RTX 4060 8 GB VRAM. RAM unknown until T0.1.
- D-002 2026-10-07 ACCEPTED Docker-only: all models and libraries run in containers, nothing installed on host.
- D-003 2026-10-07 ACCEPTED Role-based design: router, light, coder, reasoner, vision, embed. Code asks for a ROLE, config maps role -> model.
- D-004 2026-10-07 ACCEPTED Drop the dense 14B tier. coder = qwen3-coder:30b (MoE, 30.5B total / ~3.3B active, ~19 GB Q4_K_M).
- D-005 2026-10-07 ACCEPTED Backend = Ollama container first (OpenAI-free thin httpx client). Fallback = llama-swap + llama-server (adds MoE expert offload to RAM).
  Gate to switch: coder < 8 tok/s sustained, or Ollama can't keep it loaded without thrashing (decided from T1.6 numbers; ask user).
- D-006 2026-10-07 ACCEPTED Project builder uses Ollama structured output (`format` = JSON schema), NOT native tool-calling:
  qwen3-coder:30b is reported to be unreliable at tool calls.
- D-007 2026-10-07 SUPERSEDED by D-011 (embed on CPU via num_gpu: 0 still shared the instance's model slot).
- D-008 2026-10-07 ACCEPTED (updated in review) router = qwen3:4b-instruct-2507-q4_K_M, light = qwen3:8b (think:false),
  vision = qwen3-vl:4b-instruct (3.3 GB). The plain `qwen3:4b` and `qwen3-vl:4b` tags point to thinking builds (ollama.com, 2026-10-07).
  Reasoner (qwen3:30b, ~19 GB) and vision are pulled only after user approval (disk).
- D-009 2026-10-07 ACCEPTED Ollama env: MAX_LOADED_MODELS=1, NUM_PARALLEL=1, FLASH_ATTENTION=1, KV_CACHE_TYPE=q8_0 (MAX_LOADED and KV type
  overridable from .env). Benchmark MAX_LOADED_MODELS=2 as an experiment (router resident).
- D-010 2026-10-07 OPEN Newer Qwen families (3.5 / 3.6 / 3.8) are reported on Ollama. T0.5 lists them; do NOT switch without user approval. Conflicting reports exist on what `qwen3:30b` is (size/architecture) - verify with `ollama show` after pulling.
- D-011 2026-10-07 ACCEPTED Embeddings run in a second, CPU-only Ollama container `ollama-embed` (keep_alive -1).
  Why: with MAX_LOADED_MODELS=1 on one instance, each RAG lookup would evict the loaded chat model.
- D-012 2026-10-07 ACCEPTED One app image for every GPU vendor (no CUDA in it). Overlays change only the `ollama` service:
  nvidia = GPU reservation, amd = `-rocm` image + /dev/kfd /dev/dri, cpu = nothing. scripts/lib.sh picks one from TWENTYONE_GPU.
- D-013 2026-10-07 ACCEPTED Profile is selected per machine with TWENTYONE_PROFILE in .env (deliberate exception to "env only for
  paths/ports"); `profile:` in models.yaml is only the default. Why: friends' machines must not edit a shared file.
- D-014 2026-10-07 ACCEPTED App container runs as APP_UID:APP_GID (default 1000) so ./workspace files belong to the user;
  API published on 127.0.0.1 unless APP_BIND says otherwise (it can write files).
- D-015 2026-10-07 ACCEPTED RAG v2: cosine collections `*_v2`, content-hash ids, relevance cutoff rag.max_distance = 0.55
  (starting guess - tune with GET /memory/search on real data), stale-chunk pruning on full ingest only.
- D-016 2026-10-07 ACCEPTED Router: ambiguous and classifier off -> first tied role in routing.tie_break [coder, reasoner, light].
- D-017 2026-10-07 ACCEPTED Pins: ollama/ollama:0.35.1, chromadb/chroma:1.5.9 with chromadb-client==1.5.9 (latest stable 2026-10-07).
  Always bump the two Chroma pins together.
- D-018 2026-10-07 ACCEPTED Project builder: plan writes only workspace/.plans/<id>.json; approve generates one file per model call in a
  background thread and saves the manifest after every file; files that existed before the plan are never overwritten unless overwrite=true.
