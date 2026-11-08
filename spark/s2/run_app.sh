#!/bin/bash
# Starts the app on the Spark, using the Spark's model (RUNBOOK.md, part B). Run setup_app.sh once
# first. Then open http://localhost:8765 in Firefox on the Spark. Ctrl+C stops it.
#
#   ./run_app.sh                              # batch sorting by the rules and gemma3:4b together,
#                                             # upload check by the rules
#   BATCH_BACKEND=rules ./run_app.sh          # rules for both (no model)
#   BATCH_BACKEND=vlm:gemma3:4b ./run_app.sh  # batch sorting by the model alone (Nov 4's way)
#   FAST_BACKEND=vlm:gemma3:4b ./run_app.sh   # the model checks each upload too
set -euo pipefail
cd "$(dirname "$0")"
source ./paths.sh
export OLLAMA_URL=http://localhost:8080/ollama
export BATCH_BACKEND="${BATCH_BACKEND:-rules+vlm:gemma3:4b}"
export FAST_BACKEND="${FAST_BACKEND:-rules}"
export SESSION_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
read -r -s -p "Open WebUI API key (not shown): " OLLAMA_API_KEY; echo
read -r -s -p "Pick a caseworker password for the demo, 10+ characters (not shown): " \
  SEED_CASEWORKER_PASSWORD; echo
export OLLAMA_API_KEY SEED_CASEWORKER_PASSWORD
cd app
mkdir -p data
PYTHONPATH=src .venv/bin/python -m lintel.app.seed
unset SEED_CASEWORKER_PASSWORD
echo "Open http://localhost:8765 in Firefox. Sign in as casey.ontario with the password you picked."
PYTHONPATH=src exec .venv/bin/uvicorn lintel.app.main:create_app --factory --port 8765
