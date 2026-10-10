#!/usr/bin/env bash
# Run the unit tests inside the app image (no Ollama, Chroma or GPU needed).
#   scripts/test.sh                 all tests
#   scripts/test.sh tests/test_router.py -k override
set -euo pipefail
source "$(dirname "$0")/lib.sh"
$COMPOSE build --quiet app
$COMPOSE run --rm --no-deps -T app pytest "$@"
