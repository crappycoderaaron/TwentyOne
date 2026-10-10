# REPOMAP (v2) - each source file, its job, who uses it
| file | job | used by |
|---|---|---|
| app/src/main.py | FastAPI endpoints, error -> HTTP mapping | uvicorn |
| app/src/settings.py | load + validate config/*.yaml, profile merge, env paths | every module |
| app/src/llm.py | Ollama client: chat (role, fallbacks, lock, timings), embed, tags, ps, warm, pull | main, router, rag, ingest, tools |
| app/src/router.py | prompt -> role (override, image, rules, classifier, tie-break), routing.jsonl | main |
| app/src/rag.py | Chroma client, collections, retrieve() with cutoff, search() | main, ingest |
| app/src/ingest.py | chunking, content-hash ids, embed + upsert, prune, sources | main |
| app/src/tools/file_tool.py | sandboxed create_file / create_folder | main, project_builder |
| app/src/tools/project_builder.py | plan / approve / resume with manifests | main |
| app/src/tools/pull_models.py | CLI: pull or check models per instance | scripts/pull-models.sh, verify.sh |
| app/src/tools/bench.py | CLI: per-role benchmark -> BENCH.md | scripts/bench.sh |
| app/src/tools/clean_conversations.py | CLI: ChatGPT/Claude exports -> cleaned_conversations.json | scripts/clean-exports.sh |
| app/tests/* | pytest suite (fakes.py = Ollama + Chroma stand-ins) | scripts/test.sh, verify.sh |
| config/models.yaml | roles -> models + options, fallbacks, backend URLs | settings |
| config/routing.yaml, rag.yaml, project.yaml, prompts.yaml | routing rules, retrieval, builder limits, prompt text | settings |
| config/profiles/*.yaml | per-hardware overrides | settings (TWENTYONE_PROFILE) |
| docker-compose.yml (+ .nvidia/.amd/.cpu) | chromadb, ollama, ollama-embed, app (+ GPU for ollama) | scripts/lib.sh |
| scripts/*.sh | up, pull-models, bench, test, verify, clean-exports, migrate-v2 | you / the agent |
