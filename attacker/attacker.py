# Runs the attacks against the LLM server and logs what happened.
# Pick attacks with the ATTACK env var: a name, a comma list, or "all".
#   ATTACK=recon        one attack
#   ATTACK=recon,flood  a few, in order
#   ATTACK=all          every attack that's registered
import os
import random
import signal
import sys
import threading

from attacks import load_all
from attacks.base import REGISTRY
from common import ensure_log, target_from_env


def pick(which):
    if which == "all":
        return list(REGISTRY)
    names = [a.strip() for a in which.split(",") if a.strip()]
    unknown = [n for n in names if n not in REGISTRY]
    if unknown:
        print(f"unknown attacks: {unknown}. available: {list(REGISTRY)}")
        sys.exit(1)
    return names


def main():
    load_all()
    if not REGISTRY:
        print("no attacks registered")
        sys.exit(1)

    stop = threading.Event()
    # docker compose stop sends SIGTERM; stop cleanly instead of dying mid-request
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    base_url, host, port = target_from_env()
    seed = os.environ.get("SEED")
    names = pick(os.environ.get("ATTACK", "recon"))

    ensure_log()
    print(f"target {base_url} ({host}:{port}), attacks: {names}")

    for name in names:
        if stop.is_set():
            break
        # one seeded rng per attack, so the same SEED replays the same run
        rng = random.Random(f"{seed}-{name}") if seed else random.Random()
        attack = REGISTRY[name](base_url, host, port, stop, rng)
        print(f"--- {name}: {attack.description}")
        try:
            attack.run()
        except Exception as e:
            print(f"attack {name} crashed: {type(e).__name__}: {e}")

    print("done")


if __name__ == "__main__":
    main()
