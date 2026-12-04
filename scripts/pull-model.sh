#!/usr/bin/env bash
# Downloads the models into the llm-server container (only needed once).
set -euo pipefail

MODEL="${MODEL:-qwen2.5:0.5b}"
# small embedding model, the client uses it for /api/embed
EMBED_MODEL="${EMBED_MODEL:-all-minilm}"

docker compose exec llm-server ollama pull "$MODEL"
docker compose exec llm-server ollama pull "$EMBED_MODEL"
