#!/usr/bin/env bash
# Starts ollama, the rate limit and suricata.
# The log folders are made first: if docker makes them, they belong to root
# and nginx (which runs as my user) can't write its log.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p logs/nginx logs/suricata logs/gate
docker compose up -d --wait
