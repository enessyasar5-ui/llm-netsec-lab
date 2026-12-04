#!/usr/bin/env bash
# Starts the normal-traffic client. Settings can be changed like:
#   DURATION=300 USERS=3 SEED=1 ./scripts/run-traffic.sh
set -euo pipefail

# if docker creates ./logs itself it belongs to root and the client can't write there
mkdir -p logs

docker compose --profile traffic up --build client
