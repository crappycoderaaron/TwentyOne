#!/usr/bin/env bash
# Pull the models config/models.yaml (+ your profile) needs, each into the right Ollama container.
#   scripts/pull-models.sh                  pull `pull: now` roles, ask about `pull: ask` roles
#   scripts/pull-models.sh --check          report only (exit 1 if a required model is missing)
#   scripts/pull-models.sh --yes vision     also pull these `ask` roles without a prompt
set -euo pipefail
source "$(dirname "$0")/lib.sh"
$COMPOSE up -d ollama ollama-embed >/dev/null
$COMPOSE build --quiet app
$COMPOSE run --rm --no-deps app python -m src.tools.pull_models "$@"
