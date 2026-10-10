#!/usr/bin/env bash
# Benchmark every pulled role and write docs/agent/BENCH.md (T1.6).
#   scripts/bench.sh                      all pulled roles
#   scripts/bench.sh --roles light,coder  some roles
# Experiment from D-009:  OLLAMA_MAX_LOADED_MODELS=2 scripts/bench.sh --label "MAX_LOADED_MODELS=2"
# (appends instead of overwriting when --label is given)
set -euo pipefail
source "$(dirname "$0")/lib.sh"
$COMPOSE up -d ollama ollama-embed >/dev/null
$COMPOSE build --quiet app
out=docs/agent/BENCH.md
if printf '%s ' "$@" | grep -q -- '--label'; then
  { echo; $COMPOSE run --rm --no-deps -T app python -m src.tools.bench "$@"; } >> "$out"
else
  $COMPOSE run --rm --no-deps -T app python -m src.tools.bench "$@" > "$out"
fi
tail -n 12 "$out"
