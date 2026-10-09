# AGENTS.md

TwentyOne is a fully local AI assistant: a FastAPI service (`app/`) that runs GGUF
models in-process through `llama-cpp-python` and uses ChromaDB for RAG memory. Everything
runs in Docker; the host only provides model files and data folders.

## Layout

```
app/
  src/
    main.py            FastAPI app and every HTTP endpoint (port 7000)
    config.py          All env-driven settings; the only place os.environ is read
    models.py          Lazy model loaders; chat and vision swap so only one large model is in memory
    rag.py             Chroma client, embed_text(), retrieve() over the three collections
    ingest.py          Chunks and embeds conversations, documents, coding issues into Chroma
    router.py          choose_role() keyword routing and build_prompt()
    tools/
      file_tool.py     Sandboxed create_file / create_folder (safe_resolve keeps paths in WORKSPACE_DIR)
      project_tool.py  Asks the chat model for a JSON plan, then runs it via file_tool.execute_action
  Dockerfile.nvidia    Runtime image, CUDA build of llama-cpp-python (CUDA_ARCH build arg)
  Dockerfile.amd       Runtime image, ROCm/HIP build (ROCM_GPU_TARGET build arg)
  Dockerfile.cpu       Runtime image, OpenBLAS build
  requirements.txt     Runtime deps (llama-cpp-python is installed separately in each Dockerfile)
docker-compose.yml           Base: chromadb service, plus the `download` profile model downloader
docker-compose.{nvidia,amd,cpu}.yml   Overlay that adds the `app` service for one GPU backend
scripts/download_models.sh   Runs inside the downloader container, fills the `twentyone_models` volume
.devcontainer/               Editing environment for Rider/VS Code (not the runtime image)
.env.example                 Template for .env (model filenames, GPU layers, context sizes, arch)
```

Host directories mounted into the app container (all git-ignored, never commit them):
`data/`, `cleaned/` (expects `cleaned/cleaned_conversations.json`), `rag/documents/`
(.txt, .md, .pdf), `rag/coding_issues/` (`log.jsonl`), `rag/chroma/` (Chroma storage),
`workspace/` (where the AI writes files).

## Setup

```bash
cp .env.example .env          # then set CUDA_ARCH or ROCM_GPU_TARGET and model filenames
```

Models: the NVIDIA overlay reads models from the external Docker volume `twentyone_models`;
the AMD and CPU overlays bind-mount `~/models` instead.

```bash
docker compose --profile download run --rm downloader   # fill twentyone_models (NVIDIA path)
```

## Build and run

Always combine the base file with exactly one backend overlay:

```bash
docker compose -f docker-compose.yml -f docker-compose.nvidia.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.amd.yml    up -d --build
docker compose -f docker-compose.yml -f docker-compose.cpu.yml    up -d --build

docker compose -f docker-compose.yml -f docker-compose.nvidia.yml logs -f app
docker compose -f docker-compose.yml -f docker-compose.nvidia.yml down
```

Smoke test once it is up:

```bash
curl http://localhost:7000/health
curl -X POST http://localhost:7000/ingest
curl -X POST http://localhost:7000/ask -H "Content-Type: application/json" \
  -d '{"question": "how do I fix a module not found error"}'
```

Running outside Docker (from `app/`, with Chroma reachable and models at `/models`):

```bash
cd app && CHROMA_HOST=localhost uvicorn src.main:app --host 0.0.0.0 --port 7000 --reload
```

## Test

There is no test suite yet. The convention for adding one:

- `pytest`, tests in `app/tests/test_<module>.py`, run from `app/` so `src.` imports resolve.
- `app/tests/conftest.py` puts stub modules for `llama_cpp` and `chromadb` into
  `sys.modules`, so tests never need a GPU, model files or a Chroma server.
- Point the workspace at a temp dir with `monkeypatch.setattr("src.tools.file_tool.WORKSPACE_DIR", tmp_path)`.
  Modules bind config values at import, so patch the name in the module that uses it.
- Endpoints are tested with `fastapi.testclient.TestClient`, with the model, retrieve and
  ingest functions monkeypatched on `src.main`.
- Test-only deps (`pytest`, `httpx`) never go in `app/requirements.txt`; that file ships in the runtime image.

```bash
python3 -m venv .venv && .venv/bin/pip install -r app/requirements.txt pytest httpx
cd app && ../.venv/bin/python -m pytest -q
```

If `.venv/bin/python` is a dangling link (the venv was made for a Python that has since been
upgraded), delete `.venv` and recreate it with the command above.

Lint/format (installed in the devcontainer): `black app/src` and `pylint app/src`.

## Conventions

- Python 3.12 in the images. Type hints on public functions, `list[str]` / `X | None` style.
- Imports are absolute from the `src` package (`from src.config import ...`); the app runs as `src.main:app`.
- New settings go in `config.py`, read from env with a default, and get a commented entry in
  `.env.example`. Do not read `os.environ` elsewhere.
- Heavy objects (models, Chroma client) are module-level singletons created lazily in a
  `get_*()` function. Never load a model at import time. Keep the chat/vision swap in
  `models.py` intact: only one large model may be resident.
- Anything that writes to disk on behalf of the model or a request goes through
  `file_tool.safe_resolve` so it cannot escape `WORKSPACE_DIR`.
- Tool functions return a dict with `"status": "ok" | "error"` (plus `"error"` text) rather
  than raising to the HTTP layer.
- Endpoints: one Pydantic request model per endpoint, defined right above it, under a
  `# ── Name ──` banner comment like the existing sections in `main.py`.
- Logging is `print()` with a `[module]` prefix, e.g. `print("[models] Loading chat: ...")`.
- New dependencies go in `app/requirements.txt` and in the pip list in
  `.devcontainer/Dockerfile.devcontainer`. If a change touches one Dockerfile, check whether the
  other two backends need the same change.
- Never commit `.env`, model files (`*.gguf`) or the mounted data directories.
- Commit messages: short imperative summary line.
