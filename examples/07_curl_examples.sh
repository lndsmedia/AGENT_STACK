#!/usr/bin/env bash
# 07_curl_examples.sh — Hit every public AgentStack endpoint with curl.
#
# Make this script executable (Linux/macOS):  chmod +x examples/07_curl_examples.sh
# On Windows, run with: bash examples/07_curl_examples.sh
#
# Start the server first:
#   agentstack-cli serve --host 127.0.0.1 --port 8000
#
# If AGENTSTACK_API_TOKEN is set in your environment, requests are sent with
# a bearer token. Otherwise we send unauthenticated requests (the server only
# enforces auth when the env var is set on its side too).

set -euo pipefail

URL="${AGENTSTACK_SERVER_URL:-http://127.0.0.1:8000}"

# Build an auth header only if a token is configured. Using an array keeps
# things safe when the variable is empty.
AUTH_ARGS=()
if [[ -n "${AGENTSTACK_API_TOKEN:-}" ]]; then
  AUTH_ARGS=(-H "Authorization: Bearer ${AGENTSTACK_API_TOKEN}")
fi

echo "== GET /v1/health =="
# Liveness probe. Returns {"status": "ok"} when the server is up. No auth.
curl -sS "${URL}/v1/health"
echo -e "\n"

echo "== GET /v1/status =="
# Detailed runtime info: loaded models, memory usage, active plugins.
curl -sS "${AUTH_ARGS[@]}" "${URL}/v1/status"
echo -e "\n"

echo "== GET /v1/models =="
# Lists registered models and whether each is in placeholder mode.
curl -sS "${AUTH_ARGS[@]}" "${URL}/v1/models"
echo -e "\n"

echo "== POST /v1/process =="
# The main inference endpoint. Body: {"input": "...", "mode": "auto"}.
# Mode can be: auto | ask | plan | build.
curl -sS "${AUTH_ARGS[@]}" \
  -H "Content-Type: application/json" \
  -d '{"input": "Write a Python one-liner to flatten a list of lists.", "mode": "auto"}' \
  "${URL}/v1/process"
echo -e "\n"

echo "== POST /v1/chain =="
# Run a named chain. Body: {"chain": "code_review", "input": "...", "mode": "plan"}.
curl -sS "${AUTH_ARGS[@]}" \
  -H "Content-Type: application/json" \
  -d '{"chain": "code_review", "input": "def add(a,b): return a+b", "mode": "plan"}' \
  "${URL}/v1/chain"
echo -e "\n"

echo "== POST /v1/ingest =="
# Add a document to the retrieval store. Body: {"text": "...", "source": "..."}.
curl -sS "${AUTH_ARGS[@]}" \
  -H "Content-Type: application/json" \
  -d '{"text": "AgentStack is a local-first AI orchestration platform.", "source": "marketing"}' \
  "${URL}/v1/ingest"
echo -e "\n"

echo "== GET /v1/knowledge =="
# Query the retrieval store. Pass the query as a `q` parameter.
curl -sS "${AUTH_ARGS[@]}" --get \
  --data-urlencode "q=What is AgentStack?" \
  "${URL}/v1/knowledge"
echo
