#!/usr/bin/env bash
# Checks that the server is up and answers a prompt.
# Note: none of these requests need a password or token.
set -euo pipefail

URL="${URL:-http://127.0.0.1:11434}"
MODEL="${MODEL:-qwen2.5:0.5b}"

echo "== version"
curl -sf "$URL/api/version"
echo

echo "== installed models (anyone can see this)"
curl -sf "$URL/api/tags"
echo

echo "== generate"
curl -sf "$URL/api/generate" \
  -d "{\"model\": \"$MODEL\", \"prompt\": \"Say hello in one short sentence.\", \"stream\": false}"
echo
echo
echo "OK"
