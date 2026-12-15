#!/usr/bin/env bash
# Runs every scenario one after the other. Each run gets its own folder in
# results/runs/<scenario>-<target>/ with the client, attacker, nginx and suricata logs.
#
# scenarios: baseline (only normal users), flood, resource
# targets:   direct (users and attacker talk to ollama), ratelimit (through nginx)
#            and gate (through my gate, see run-queue.sh)
#
# Every run: start suricata + nginx fresh, start the normal users, wait
# ATTACK_DELAY seconds, run the attack, wait for the users to finish.
# Takes about 6 x (DURATION + a bit), so ~35 minutes with the defaults.
#
#   ./scripts/run-experiments.sh
#   SCENARIOS="baseline flood" TARGETS=direct DURATION=120 ./scripts/run-experiments.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SCENARIOS="${SCENARIOS:-baseline flood resource}"
TARGETS="${TARGETS:-direct ratelimit}"
DURATION="${DURATION:-300}"        # how long the normal users run
ATTACK_DELAY="${ATTACK_DELAY:-60}" # normal traffic first, so there's a before/after
SEED="${SEED:-42}"                 # same users doing the same things in every run
RUNS_DIR="${RUNS_DIR:-results/runs}" # run-repeats.sh puts every repeat in its own folder

docker compose --profile traffic --profile attack build -q
docker compose up -d --wait llm-server

for target in $TARGETS; do
  case "$target" in
    direct)    url=http://llm-server:11434 ;;
    ratelimit) url=http://ratelimit:8080 ;;
    gate)      url=http://gate:8000 ;;
    *) echo "unknown target $target"; exit 1 ;;
  esac
  for scenario in $SCENARIOS; do
    name="$scenario-$target"
    dir="$RUNS_DIR/$name"
    echo "=== $name"
    rm -rf "$dir"
    mkdir -p "$dir/nginx" "$dir/suricata" "$dir/gate"
    export LOG_DIR="./$dir" TARGET="$url" SEED

    # fresh sensor and nginx so their logs only have this run in them
    # a fresh gate too, so its budgets start full and it writes into this folder
    extra=""
    if [ "$target" = gate ]; then extra=gate; fi
    docker compose up -d --force-recreate --wait sensor ratelimit $extra > /dev/null 2>&1
    sleep 5

    start=$(date +%s.%N)
    DURATION="$DURATION" docker compose --profile traffic up -d client > /dev/null 2>&1
    sleep "$ATTACK_DELAY"

    attack_start=$(date +%s.%N)
    case "$scenario" in
      baseline) ;;
      flood)
        ATTACK=flood FLOOD_DURATION=180 FLOOD_CONCURRENCY=20 \
          docker compose --profile attack run --rm attacker > /dev/null 2>&1 ;;
      resource)
        ATTACK=resource RESOURCE_REQUESTS=2 \
          docker compose --profile attack run --rm attacker > /dev/null 2>&1 ;;
      *) echo "unknown scenario $scenario"; exit 1 ;;
    esac
    attack_end=$(date +%s.%N)

    docker wait client > /dev/null
    end=$(date +%s.%N)
    docker compose rm -f client > /dev/null 2>&1
    # stopping suricata makes it write out everything it still has in memory
    docker compose stop sensor > /dev/null 2>&1

    cat > "$dir/meta.json" <<EOF
{"name": "$name", "scenario": "$scenario", "target": "$target",
 "start": $start, "attack_start": $attack_start, "attack_end": $attack_end, "end": $end,
 "duration": $DURATION, "attack_delay": $ATTACK_DELAY, "seed": "$SEED", "parallel": "${OLLAMA_NUM_PARALLEL:-1}",
 "queue": "${GATE_QUEUE:-off}", "concurrency": "${RESOURCE_CONCURRENCY:-1}"}
EOF
  done
done

echo "done. now run: ./scripts/analyze.sh"
