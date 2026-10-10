#!/usr/bin/env bash
# One-time, after extracting the v2 overlay: remove files from the llama-cpp-python version that v2 replaces.
# Safe to run twice. Uses `git rm` for tracked files so the change shows up in your commit.
set -euo pipefail
cd "$(dirname "$0")/.."
old=(
  app/src/models.py app/src/config.py app/src/injest.py app/src/tools/project_tool.py
  app/Dockerfile.nvidia app/Dockerfile.amd app/Dockerfile.cpu
  scripts/download_models.sh .devcontainer/Dockerfile.devcontainer GITIGNORE_ADD.txt
)
removed=0
for f in "${old[@]}"; do
  [ -e "$f" ] || continue
  if git ls-files --error-unmatch "$f" >/dev/null 2>&1; then git rm -q "$f"; else rm -f "$f"; fi
  echo "removed $f"; removed=$((removed + 1))
done
echo "$removed old file(s) removed."
if [ -d .venv ]; then
  echo "NOTE: .venv/ is a host Python environment (Rider). This project is Docker-only: delete it with  rm -rf .venv"
fi
echo "Leftovers to delete once v2 works (PLAN T5.3 asks first): Docker volume twentyone_models (old GGUFs, ~16 GB),"
echo "  ~/models, and old CUDA image layers (docker image prune)."
