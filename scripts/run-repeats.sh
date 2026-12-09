#!/usr/bin/env bash
# One run per scenario is an anecdote, not a result. This runs the experiments again
# with different seeds, and with ollama working on 1, 2 or 4 requests at the same time
# (OLLAMA_NUM_PARALLEL), to see if the numbers hold or if they were just my setup.
# Every combination gets its own folder: results/repeats/p<parallel>-seed<seed>/<run>/
#
# The full thing is 3 x 5 x 6 runs, about 10 hours. Smaller, for example:
#   PARALLELS="1 4" SEEDS="1 2 3" SCENARIOS="baseline resource" ./scripts/run-repeats.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SEEDS="${SEEDS:-1 2 3 4 5}"
PARALLELS="${PARALLELS:-1 2 4}"

for p in $PARALLELS; do
  # exported so run-experiments.sh starts ollama with the same setting
  export OLLAMA_NUM_PARALLEL="$p"
  docker compose up -d --force-recreate --wait llm-server > /dev/null 2>&1
  for s in $SEEDS; do
    echo "##### parallel $p, seed $s"
    RUNS_DIR="results/repeats/p$p-seed$s" SEED="$s" ./scripts/run-experiments.sh
  done
done

echo "all repeats done"
