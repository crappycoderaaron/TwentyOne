# TwentyOne AI

A fully local, private AI assistant. No cloud. No subscriptions.

## Before you start
Read [HARDWARE.md](HARDWARE.md) to pick the right model for your GPU.

## Quick start

```bash
# 1. Copy config
cp .env.example .env

# 2. Download models into ~/models/
pip install huggingface-hub
huggingface-cli download bartowski/Qwen2.5-Coder-14B-Instruct-GGUF \
  Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf --local-dir ~/models
huggingface-cli download nomic-ai/nomic-embed-text-v1.5-GGUF \
  nomic-embed-text-v1.5.Q8_0.gguf --local-dir ~/models

# 3. Start (NVIDIA)
docker compose -f docker-compose.yml -f docker-compose.nvidia.yml up -d

# 4. Ingest your data
curl -X POST http://localhost:7000/ingest

# 5. Ask a question
curl -X POST http://localhost:7000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "how do I fix a module not found error"}'
```

See HARDWARE.md for AMD, CPU, and Windows setup.

## Endpoints
| Endpoint | Method | What it does |
|---|---|---|
| /health | GET | Check the service is running |
| /ask | POST | Ask a text question |
| /ask-image | POST | Ask with an image attached |
| /ingest | POST | Build/update the memory database |
| /issue | POST | Log a coding issue immediately |
| /create-project | POST | Ask AI to create a project structure |
| /create-file | POST | Create a single file |
| /create-folder | POST | Create a folder |