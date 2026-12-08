# Sends "normal" traffic to the Ollama server, like a few people using a chat app.
# Every request is written to a jsonl log so I can later check which traffic was benign.
import json
import os
import random
import signal
import sys
import threading
import time

import ollama

HOST = os.environ.get("OLLAMA_HOST", "http://llm-server:11434")
MODEL = os.environ.get("MODEL", "qwen2.5:0.5b")
# qwen can't do embeddings in this ollama version, so a small separate model for that
EMBED_MODEL = os.environ.get("EMBED_MODEL", "all-minilm")
USERS = int(os.environ.get("USERS", "2"))
THINK_TIME = float(os.environ.get("THINK_TIME", "8"))  # average seconds between requests
DURATION = float(os.environ.get("DURATION", "600"))   # 0 = run until stopped
SEED = os.environ.get("SEED")
LOG_FILE = os.environ.get("LOG_FILE", "/logs/client.jsonl")
# "heavy" users are normal people who now and then paste a long text and ask for a
# summary. They cost a lot like the resource attack, but they're legit, so the gate
# shouldn't block them. 0 by default so the old experiments stay the same.
HEAVY_USERS = int(os.environ.get("HEAVY_USERS", "0"))
HEAVY_THINK_TIME = float(os.environ.get("HEAVY_THINK_TIME", "60"))
HEAVY_DOC_CHARS = int(os.environ.get("HEAVY_DOC_CHARS", "6000"))  # about 1500 tokens

# keep answers short, the model runs on CPU
OPTIONS = {"num_predict": 150, "temperature": 0.7}

# what a user does after opening the app (weights add up to 100)
ACTIONS = ["chat", "generate", "embed", "show"]
WEIGHTS = [70, 15, 10, 5]

log_lock = threading.Lock()
stop = threading.Event()


def load_prompts():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts.txt")
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def write_log(entry):
    entry["label"] = "benign"
    line = json.dumps(entry)
    with log_lock, open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def call(user, session, endpoint, stream, fn, kind="normal"):
    # runs one request, measures it and logs it. errors are logged, not raised
    start = time.time()
    entry = {"ts_start": start, "user": user, "kind": kind, "session": session,
             "endpoint": endpoint, "stream": stream}
    result = None
    try:
        result, counts = fn()
        entry["status"] = "ok"
        entry.update(counts)
    except Exception as e:
        entry["status"] = f"error: {type(e).__name__}: {e}"
        # e.g. 429 when the rate limit says no
        entry["http_status"] = getattr(e, "status_code", None)
    entry["ts_end"] = time.time()
    entry["latency_ms"] = round((entry["ts_end"] - start) * 1000)
    write_log(entry)
    return result


def counts_from(resp):
    return {"prompt_eval_count": resp.get("prompt_eval_count"),
            "eval_count": resp.get("eval_count")}


def do_chat(client, history):
    # streaming, like a chat UI that prints the answer word by word
    answer = ""
    last = None
    start = time.time()
    ttft = None
    for chunk in client.chat(model=MODEL, messages=history, stream=True, options=OPTIONS):
        piece = chunk["message"]["content"]
        # time to first token: how long the user stares at an empty answer
        if piece and ttft is None:
            ttft = round((time.time() - start) * 1000)
        answer += piece
        last = chunk
    history.append({"role": "assistant", "content": answer})
    counts = counts_from(last)
    counts["ttft_ms"] = ttft
    return answer, counts


def make_document(prompts, rng):
    # a long "notes" text, made of random lines from prompts.txt. The model doesn't care
    # what it says, only how long it is, and this way it's the same for the same SEED
    lines = []
    while sum(len(x) + 1 for x in lines) < HEAVY_DOC_CHARS:
        lines.append(rng.choice(prompts))
    return "Summarize these meeting notes in 5 bullet points:\n\n" + "\n".join(lines)


def heavy_loop(user, prompts, rng):
    client = ollama.Client(host=HOST, timeout=300)
    session = 0
    while not stop.is_set():
        stop.wait(rng.expovariate(1 / HEAVY_THINK_TIME))
        if stop.is_set():
            break
        session += 1
        history = [{"role": "user", "content": make_document(prompts, rng)}]
        call(user, session, "/api/chat", True, lambda h=history: do_chat(client, h), kind="heavy")


def do_generate(client, prompt):
    resp = client.generate(model=MODEL, prompt=prompt, stream=False, options=OPTIONS)
    return resp["response"], counts_from(resp)


def do_embed(client, prompt):
    resp = client.embed(model=EMBED_MODEL, input=prompt)
    return resp["embeddings"], {"prompt_eval_count": resp.get("prompt_eval_count"),
                                "eval_count": None}


def do_show(client):
    resp = client.show(MODEL)
    return resp, {"prompt_eval_count": None, "eval_count": None}


def wait(rng):
    # people don't type at a fixed speed, so the pause is random
    stop.wait(rng.expovariate(1 / THINK_TIME))


def user_loop(user, prompts, rng):
    # first answers on CPU can take a while (model has to load), so a long timeout
    client = ollama.Client(host=HOST, timeout=300)
    session = 0
    while not stop.is_set():
        session += 1
        # chat apps usually ask which models exist when they open
        call(user, session, "/api/tags", False, lambda: (client.list(), {}))
        history = []
        for _ in range(rng.randint(1, 5)):
            if stop.is_set():
                break
            wait(rng)
            if stop.is_set():
                break
            action = rng.choices(ACTIONS, WEIGHTS)[0]
            prompt = rng.choice(prompts)
            # the lambdas run right away inside call(); h=history / p=prompt just
            # makes it explicit which values they use
            if action == "chat":
                history.append({"role": "user", "content": prompt})
                call(user, session, "/api/chat", True, lambda h=history: do_chat(client, h))
            elif action == "generate":
                call(user, session, "/api/generate", False, lambda p=prompt: do_generate(client, p))
            elif action == "embed":
                call(user, session, "/api/embed", False, lambda p=prompt: do_embed(client, p))
            else:
                call(user, session, "/api/show", False, lambda: do_show(client))
        # short break before the next session
        wait(rng)


def model_installed():
    try:
        models = ollama.Client(host=HOST, timeout=30).list()
    except Exception as e:
        print(f"can't reach {HOST}: {e}")
        return False
    names = [m["model"] for m in models["models"]]
    # ollama adds ":latest" when there's no tag
    missing = [m for m in (MODEL, EMBED_MODEL)
               if m not in names and f"{m}:latest" not in names]
    if missing:
        print(f"missing models: {missing} (found: {names})")
        print("run ./scripts/pull-model.sh first")
        return False
    return True


def main():
    # docker compose stop sends SIGTERM, treat it like ctrl+c
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    if not model_installed():
        sys.exit(1)
    os.makedirs(os.path.dirname(LOG_FILE) or ".", exist_ok=True)
    # check this before starting, otherwise every thread crashes on its own
    try:
        open(LOG_FILE, "a").close()
    except PermissionError:
        print(f"can't write to {LOG_FILE}. if docker made ./logs as root, use ./scripts/run-traffic.sh")
        sys.exit(1)
    prompts = load_prompts()
    print(f"{USERS} users, ~{THINK_TIME}s between requests, model {MODEL}, log {LOG_FILE}")
    if HEAVY_USERS:
        print(f"{HEAVY_USERS} heavy users, a ~{HEAVY_DOC_CHARS} character summary every ~{HEAVY_THINK_TIME}s")

    # one random generator per user so the same SEED gives the same run
    threads = []
    for i in range(USERS):
        rng = random.Random(f"{SEED}-{i}") if SEED else random.Random()
        t = threading.Thread(target=user_loop, args=(i + 1, prompts, rng), daemon=True)
        t.start()
        threads.append(t)
    # heavy users get the numbers after the normal ones and their own generators,
    # so adding them doesn't change what the normal users do
    for i in range(HEAVY_USERS):
        rng = random.Random(f"{SEED}-heavy-{i}") if SEED else random.Random()
        t = threading.Thread(target=heavy_loop, args=(USERS + i + 1, prompts, rng), daemon=True)
        t.start()
        threads.append(t)

    try:
        if DURATION > 0:
            stop.wait(DURATION)
        else:
            stop.wait()
    except KeyboardInterrupt:
        pass
    print("stopping, waiting for running requests to finish...")
    stop.set()
    for t in threads:
        t.join(timeout=320)


if __name__ == "__main__":
    main()
