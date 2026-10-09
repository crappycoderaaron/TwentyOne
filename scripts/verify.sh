#!/usr/bin/env bash
# Usage: scripts/verify.sh <0..5>   Docker-only checks. Prints PASS/FAIL, exits 1 if any FAIL.
# The agent may EXTEND this file as phases land, but never weaken a check to make it pass.
# GPU overlay comes from TWENTYONE_GPU (env or .env, default nvidia) - see scripts/lib.sh.
set -u
source "$(dirname "$0")/lib.sh"
fail=0
ok(){ echo "PASS  $1"; }
bad(){ echo "FAIL  $1"; fail=1; }
check(){ local n="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$n"; else bad "$n"; fi; }
post(){ curl -s -m 600 -X POST "$API$1" -H 'Content-Type: application/json' -d "$2"; }
unit(){ $COMPOSE run --rm --no-deps -T app pytest -q "$@"; }
export -f post; export API COMPOSE

p0(){
  check "AUDIT.md exists"        test -s docs/agent/AUDIT.md
  check "REPOMAP.md exists"      test -s docs/agent/REPOMAP.md
  check "STATE.md has RAM measured" bash -c '! grep -q "RAM: UNKNOWN" docs/agent/STATE.md && grep -q "RAM:" docs/agent/STATE.md'
  # baseline tag is created in START_HERE.md step 2; phase 0 may only touch docs/ and scripts/
  check "no app/config changes in phase 0" bash -c \
    'git rev-parse -q --verify t1-baseline >/dev/null && ! git diff --name-only t1-baseline -- app config docker-compose*.yml | grep -q .'
}
p1(){
  check "compose config valid"    $COMPOSE config -q
  check "no llama-cpp-python"     bash -c '! grep -rqi "llama[-_]cpp" app/requirements.txt app/Dockerfile app/src'
  check "config files present"    test -s config/models.yaml -a -s config/routing.yaml -a -s config/rag.yaml
  check "ollama container healthy"       bash -c "$COMPOSE ps ollama | grep -qi healthy"
  check "ollama-embed container healthy" bash -c "$COMPOSE ps ollama-embed | grep -qi healthy"
  check "required models pulled"  $COMPOSE run --rm --no-deps -T app python -m src.tools.pull_models --check
  check "settings + llm unit tests" unit tests/test_settings.py tests/test_llm.py
  check "/health"                 bash -c "curl -sf -m 10 $API/health"
  check "/health deep all ok"     bash -c "curl -s -m 20 '$API/health?deep=true' | grep -q '\"status\":\"ok\"'"
  check "/ask returns answer"     bash -c "post /ask '{\"question\":\"/fast Say hi in 3 words\"}' | grep -q '\"answer\"'"
  check "BENCH.md exists"         test -s docs/agent/BENCH.md
}
p2(){
  p1
  check "router unit tests"       unit tests/test_router.py
  check "/ask exposes role+model" bash -c "post /ask '{\"question\":\"/code write a fizzbuzz in python\"}' | grep -q '\"model\"'"
  check "/models lists roles"     bash -c "curl -s -m 20 $API/models | grep -q '\"roles\"'"
  check "routing log written"     test -s logs/routing.jsonl
}
p3(){
  check "ingest tests"            unit tests/test_ingest.py
  check "file_tool tests"         unit tests/test_file_tool.py
  check "api tests"               unit tests/test_api.py
  check "path escape rejected"    bash -c "post /create-file '{\"path\":\"../escape.txt\",\"content\":\"x\"}' | grep -qi 'error'"
  check "ingest runs"             bash -c "post '/ingest?only=coding_issues' '{}' | grep -q '\"done\"'"
}
p4(){
  check "project tests"           unit tests/test_project.py
  check "/project/plan works"     bash -c "post /project/plan '{\"request\":\"hello world python script\",\"project_name\":\"vtest\"}' | grep -q 'plan_id'"
}
p5(){
  check "README is docker-based"  grep -q "docker compose" README.md
  check "no host pip in README"   bash -c '! grep -nE "^\s*pip install" README.md'
  check "HARDWARE mentions 4060"  grep -q "4060" HARDWARE.md
  check "HARDWARE has measured numbers" grep -qi "tok/s" HARDWARE.md
}

case "${1:-}" in
  0) p0;; 1) p1;; 2) p2;; 3) p3;; 4) p4;; 5) p5;;
  *) echo "usage: $0 <0..5>"; exit 2;;
esac
echo; [ $fail -eq 0 ] && echo "ALL PASS (phase $1)" || echo "SOME FAILED (phase $1)"
exit $fail
