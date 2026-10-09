# shellcheck shell=bash
# Shared by scripts/*.sh. Sets COMPOSE from TWENTYONE_GPU (env, then .env, default nvidia).
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
if [ -z "${TWENTYONE_GPU:-}" ] && [ -f .env ]; then
  TWENTYONE_GPU="$(grep -E '^TWENTYONE_GPU=' .env | tail -n 1 | cut -d= -f2- | tr -d '"'"'"' ' | cut -d'#' -f1)"
fi
TWENTYONE_GPU="${TWENTYONE_GPU:-nvidia}"
case "$TWENTYONE_GPU" in
  nvidia|amd|cpu) ;;
  *) echo "TWENTYONE_GPU must be nvidia, amd or cpu (got '$TWENTYONE_GPU')" >&2; exit 2;;
esac
COMPOSE="${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.${TWENTYONE_GPU}.yml}"
API="${API:-http://localhost:7000}"
