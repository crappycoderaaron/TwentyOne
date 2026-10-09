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
  T0.5 survey 2026-10-09 (ollama.com/library, q4_K_M sizes; nothing switched). Fit note: 8 GB VRAM + 30 GiB RAM, so
  only MoE (~3B active) models stay usable above ~8 GB; dense 27-31B at 17-20 GB spill mostly to CPU and will be slow.
  Newer Qwen/Gemma families are tagged "thinking" with NO separate instruct tags (see K2): bench with think:false first.
  - coder (now qwen3-coder:30b, MoE a3b, 18 GB):
    qwen3.6:35b-a3b-coding 23-24 GB (MoE, vision, 256K) - most likely upgrade; RAM is tight (24 GB weights in 30 GiB).
    laguna-xs-2.1 20 GB (33B MoE, 3B active, tools+thinking) · north-mini-code-1.0 (30B MoE, 3B active; size unchecked).
    Skip: qwen3.8:27b / qwen3.6:27b 17-18 GB (dense), qwen3-coder-next 52 GB, devstral-small-2 24B (dense).
  - reasoner/general (now qwen3:8b, 5.2 GB): qwen3.5:9b 6.6 GB (vision, fits in VRAM) · gemma4:12b-it-qat 7.2 GB
    (tight at num_ctx > 8K) · gemma4:26b-a4b-it-qat 16 GB (MoE, partial offload) · granite4.2:8b (size unchecked).
  - light/router (now qwen3:4b-instruct-2507, 2.5 GB, non-thinking): qwen3.5:4b-q4_K_M 3.3 GB and gemma4:e4b-it-qat
    6.1 GB are thinking-capable only; keep the current model unless think:false benchmarks fast.
  - vision (configured qwen3-vl:4b-instruct, not pulled): qwen3.5:4b 3.3 GB or qwen3.5:9b 6.6 GB (natively multimodal,
    could merge vision into light/reasoner and save a model swap) · minicpm-v4.6 1b · glm-ocr (screenshots/docs).
  Proposal: in T1.6 bench qwen3.6:35b-a3b-coding against qwen3-coder:30b, and qwen3.5:9b against qwen3:8b+vision.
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
- D-018 2026-10-09 ACCEPTED Router classifier ON (routing.yaml classifier.enabled: true), user decision at T2.5.
  Cost: ~8 s extra only on tied/ambiguous prompts while a big model is resident (BENCH.md "Router swap cost").
  Verified: "refactor the architecture" (coder 2 = reasoner 2) -> classifier picked reasoner.
