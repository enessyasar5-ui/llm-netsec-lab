#!/usr/bin/env bash
# Does the gate's line (GATE_QUEUE) help normal users? Everything goes through the gate,
# in shadow mode so the budget rejects nothing and only the line differs.
#   baseline       no attack
#   one-off/on     the attacker's 4 requests one after another, line off / on
#   atonce-off/on  all 4 sent at the same time, line off / on
# Every run gets results/queue/seed<seed>/<condition>/. Finished runs are skipped,
# so after an interruption just start it again. 25 runs, about 2.5 hours.
set -euo pipefail
cd "$(dirname "$0")/.."

SEEDS="${SEEDS:-1 2 3 4 5}"
export GATE_MODE=shadow

# name scenario queue concurrency
CONDITIONS="baseline baseline off 1
one-off resource off 1
one-on resource on 1
atonce-off resource off 4
atonce-on resource on 4"

for s in $SEEDS; do
  while read -r name scenario queue conc <&3; do
    dir="results/queue/seed$s/$name"
    if [ -f "$dir/$scenario-gate/meta.json" ]; then continue; fi
    echo "##### seed $s, $name ($(date +%H:%M))"
    GATE_QUEUE="$queue" RESOURCE_CONCURRENCY="$conc" RUNS_DIR="$dir" SEED="$s" \
      SCENARIOS="$scenario" TARGETS=gate ./scripts/run-experiments.sh < /dev/null \
      || echo "FAILED: seed $s $name"
  done 3<<< "$CONDITIONS"
done

echo "all queue runs done"
