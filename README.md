# TwentyOne AI
A local, private assistant: routes each question to the right open model, remembers your notes, chat history and
fixed bugs (RAG), reads screenshots, and scaffolds projects with an approval step. Everything runs in Docker.

Read [HARDWARE.md](HARDWARE.md) first. New here or migrating from v1: [START_HERE.md](START_HERE.md).

## Quick start
```bash
cp .env.example .env            # set TWENTYONE_GPU, TWENTYONE_PROFILE, APP_UID/APP_GID
scripts/pull-models.sh          # downloads models into Docker volumes (asks before the big optional ones)
scripts/up.sh                   # builds and starts chromadb, ollama, ollama-embed, app
curl -s -X POST localhost:7000/ask -H 'Content-Type: application/json' -d '{"question":"who is superman"}'
```
`scripts/up.sh` runs `docker compose -f docker-compose.yml -f docker-compose.<gpu>.yml up -d`, where `<gpu>` is
`nvidia` (Linux or Windows WSL2), `amd` (Linux ROCm) or `cpu`.

## Talking to it
| Endpoint | Method | What it does |
|---|---|---|
| /ask | POST `{question, role?}` | Answer with the routed model + memory. Prefix `/fast`, `/code` or `/deep` to force a role |
| /ask-image | POST form `question`, `image` | Ask about a screenshot (vision model) |
| /issue | POST `{error, cause, fix}` | Log a bug you fixed; searchable within seconds |
| /ingest | POST `?background=true&only=documents` | Load ./cleaned, ./rag/documents and the issue log into memory |
| /memory/search | GET `?q=` | See what memory matches and how close (to tune `rag.max_distance`) |
| /project/plan | POST `{request, project_name}` | AI proposes a file list; nothing is written yet |
| /project/{id}/approve | POST `{files?, remove?}` | Writes the files one by one into ./workspace/<name> |
| /project/{id}, /project/{id}/resume | GET / POST | Progress; continue after a crash |
| /create-file, /create-folder | POST | Write inside ./workspace only |
| /models, /warm?role=, /health?deep=true | GET / POST / GET | What's pulled and loaded; preload a model; service checks |

## Change a model or setting
Models, context sizes, routing rules and prompts live in `config/*.yaml`. Swap a model by editing one line in
`config/models.yaml` (or your profile in `config/profiles/`), then `scripts/pull-models.sh` and `scripts/up.sh`.

## Memory from your old chats
Put renamed exports in `./data` (`chatgpt_profile1.json`, `claude_profile1.json`, ...), then
`scripts/clean-exports.sh` and `curl -X POST "localhost:7000/ingest?background=true"`.

## Tests and checks
`scripts/test.sh` (unit tests in the container) · `scripts/verify.sh <phase>` (live checks) · `scripts/bench.sh` (speed).
