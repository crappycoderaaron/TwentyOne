#!/usr/bin/env bash
# Turn ChatGPT/Claude exports in ./data/*.json into ./cleaned/cleaned_conversations.json, inside Docker.
# Then load them into memory with:  curl -X POST "http://localhost:7000/ingest?only=conversations"
set -euo pipefail
source "$(dirname "$0")/lib.sh"
mkdir -p data cleaned
$COMPOSE build --quiet app
$COMPOSE run --rm --no-deps -T app python -m src.tools.clean_conversations
