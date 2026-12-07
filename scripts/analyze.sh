#!/usr/bin/env bash
# Turns the logs in results/runs/ into results/summary.md, summary.json and the charts.
# Runs in its own small container so I don't have to install matplotlib.
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose --profile analysis run --rm --build analysis
