#!/usr/bin/env bash
# Runs the attacker against the server. Pick attacks like:
#   ATTACK=recon ./scripts/run-attack.sh
#   ATTACK=all   ./scripts/run-attack.sh
set -euo pipefail

# if docker creates ./logs itself it belongs to root and the attacker can't write there
mkdir -p logs

docker compose --profile attack up --build attacker
