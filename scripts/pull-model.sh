#!/usr/bin/env bash
# Downloads the model into the llm-server container (only needed once).
set -euo pipefail

MODEL="${MODEL:-qwen2.5:0.5b}"

docker compose exec llm-server ollama pull "$MODEL"
