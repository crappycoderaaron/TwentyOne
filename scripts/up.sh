#!/usr/bin/env bash
# Start the stack. Creates the host folders first so Docker doesn't create them as root,
# and warns about folders the app (running as your user) can't write to.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

[ -f .env ] || { cp .env.example .env; echo "created .env from .env.example - review TWENTYONE_PROFILE and APP_UID"; }
mkdir -p workspace logs cleaned data rag/documents rag/coding_issues rag/chroma
touch rag/coding_issues/log.jsonl

bad=""
for d in workspace logs cleaned rag/coding_issues; do
  [ -w "$d" ] || bad="$bad $d"
done
if [ -n "$bad" ]; then
  echo "These folders are not writable by $(id -un) (probably created by an old root container):$bad"
  echo "Fix once with:  sudo chown -R $(id -u):$(id -g)$bad"
  exit 1
fi

$COMPOSE up -d --build "$@"
echo "waiting for the API ..."
for _ in $(seq 1 60); do
  if curl -sf -m 3 "$API/health" >/dev/null; then
    echo "up: $API  (GPU overlay: $TWENTYONE_GPU)"
    curl -s -m 10 "$API/health?deep=true"; echo
    exit 0
  fi
  sleep 2
done
echo "API did not answer within 2 minutes. Last app logs:"
$COMPOSE logs --tail=40 app
exit 1
