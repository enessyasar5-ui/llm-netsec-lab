#!/usr/bin/env bash
# Starts the optional live dashboard: exporter + prometheus + grafana.
# Then open http://127.0.0.1:3000 (no login, read-only).
# It reads the same logs as the lab, so start the lab first (./scripts/start-lab.sh).
# Stop it with: docker compose --profile monitoring stop exporter prometheus grafana
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose --profile monitoring up -d --build --wait exporter prometheus grafana
echo "dashboard: http://127.0.0.1:3000"
