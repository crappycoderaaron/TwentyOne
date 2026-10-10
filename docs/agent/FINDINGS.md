# Findings - verified 2026-10-07 against the reference code the repo was built from
All F-rows were CONFIRMED and are FIXED by the v2 overlay. Phase 0 (T0.2) only spot-checks the fix lines below.
Kit problems found in review (K1-K15) are in REVIEW.md.

| ID | Sev | Problem (old code) | Fixed in (v2) |
|----|-----|--------------------|---------------|
| F1 | H | Router cosmetic: `/ask` always used the chat model | main.py `ask()` calls `llm.chat(decision.role, ...)` |
| F2 | H | Only dense 14B; HARDWARE.md listed a non-existent "Qwen2.5-Coder 30B" | config/models.yaml roles; HARDWARE.md rewritten |
| F3 | H | In-process llama-cpp-python, 15-20 min CUDA builds | removed; Ollama service; app/Dockerfile is plain Python |
| F4 | M | Vision: `mmproj=` kwarg ignored, images never seen | llm.py `_attach_images` -> Ollama `/api/chat` images |
| F5 | M | Model swap without unload/lock | Ollama owns loading; llm.py `_gen_lock` |
| F6 | H | Whole project as one JSON array, 4096 tokens, no approval | tools/project_builder.py plan -> approve -> one file per call |
| F7 | H | Split pieces upserted under the same id; positional ids | ingest.py `chunk_id()` content hash, one record per chunk |
| F8 | L | `rfind(...) or mid` split bug | ingest.py `chunk_text()` (no rfind; hard-splits long tokens) |
| F9 | M | No nomic prefixes | llm.py `embed(kind=...)`, prefixes in models.yaml |
| F10 | M | `startswith` prefix check, no symlink check, silent overwrite | tools/file_tool.py `resolve()` / `create_file(overwrite=)` |
| F11 | M | `chroma:latest` + unpinned client | compose `chromadb/chroma:1.5.9`, `chromadb-client==1.5.9` |
| F12 | M | HEAVY_KEYWORDS matched almost everything | config/routing.yaml weighted rules + min_score/margin |
| F13 | L | `.dict()`; `/issue` re-ran the full ingest synchronously | main.py `model_dump()`, background `ingest_issue()` |
| F14 | M | One context knob; Ollama default context small | per-role `num_ctx` sent on every request |
| F15 | M | Docs promised confirmation steps and 30B-on-8 GB | approve step exists; HARDWARE.md honest until BENCH numbers |
