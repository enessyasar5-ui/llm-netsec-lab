# Small helpers shared by every attack: where the target is, and how to log.
# Same jsonl format as the client's log so the two are easy to compare later,
# only the label is "attack" instead of "benign".
import json
import os
import threading
import time
from urllib.parse import urlparse

LOG_FILE = os.environ.get("LOG_FILE", "/logs/attacker.jsonl")

_lock = threading.Lock()


def target_from_env():
    # OLLAMA_HOST looks like http://llm-server:11434
    base_url = os.environ.get("OLLAMA_HOST", "http://llm-server:11434")
    u = urlparse(base_url)
    port = u.port or (443 if u.scheme == "https" else 80)
    return base_url, u.hostname, port


def ensure_log(path=LOG_FILE):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    try:
        # fail early here instead of on the first log line deep inside an attack
        open(path, "a").close()
    except PermissionError:
        print(f"can't write to {path}. if docker made ./logs as root, use ./scripts/run-attack.sh")
        raise SystemExit(1)


class Logger:
    # one per attack, so every line already knows which attack wrote it
    def __init__(self, attack, path=LOG_FILE):
        self.attack = attack
        self.path = path

    def event(self, endpoint, start, status, **extra):
        entry = {
            "ts_start": start,
            "ts_end": time.time(),
            "attack": self.attack,
            "endpoint": endpoint,
            "status": status,
            "label": "attack",
        }
        entry["latency_ms"] = round((entry["ts_end"] - start) * 1000)
        entry.update(extra)
        line = json.dumps(entry)
        with _lock:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        print(line, flush=True)
