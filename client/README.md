# client

This is the "normal users" part of the lab. It pretends to be a couple of people using a chat app that talks to the Ollama server.

I needed this before writing any attacks. If I only ever send attack traffic, I can't tell if a detection rule is good or if it would also fire on people just using the app. So every request the client sends is logged with the label `benign`, and later I can check how many alerts landed on benign traffic.

## What it does

Each user runs in its own thread and repeats "sessions" like a real person would:

1. opens the app, which asks the server which models exist (`/api/tags`)
2. does 1 to 5 things, with a random pause between them
3. takes a short break and starts again

The things it can do, and how often:

- chat with streaming, like a chat UI printing the answer word by word (70%)
- a one-shot generate call (15%)
- an embedding request, like an app that searches its own documents (10%)
- asks for the model's details with `/api/show` (5%)

The prompts come from `prompts.txt`: 40 everyday questions (recipes, translations, small coding questions). Answers are capped at 150 tokens because the model runs on CPU and I don't want one normal request to take forever.

The pauses are random (exponential) instead of fixed, because people don't type at a fixed speed. With `SEED` set, the same seed gives the same run, which matters when I want to compare runs with and without an attack.

## Why some things are the way they are

- It uses the official `ollama` Python library, so the requests look like what a real app would send, not something I made up.
- qwen2.5 can't do embeddings in this Ollama version, so there's a second tiny model, `all-minilm`, just for `/api/embed`. `scripts/pull-model.sh` downloads both.
- Errors are logged, not raised. If the server is slow or down, I want to see that in the log, not have the client crash.
- It checks that both models are installed and that the log file is writable before starting, so it fails once with a clear message instead of in every thread.
- The container runs as a normal user, not root.

## Heavy users

Off by default. With `HEAVY_USERS=1` there's also someone who every minute or so pastes a long text and asks for a summary. I added it for the gate: my normal users only send short chats, so a gate that blocks every expensive request would look perfect on them. The heavy user is expensive too (about 1400 input tokens, ~8 s on its own), but it's legit, and the gate has to let it through.

The text is random lines from `prompts.txt` glued together, so it repeats a lot and doesn't make much sense. The model doesn't care, what matters here is how long it is. Same `SEED`, same texts.

- `HEAVY_USERS` how many (default 0)
- `HEAVY_THINK_TIME` average seconds between summaries (default 60)
- `HEAVY_DOC_CHARS` length of the text (default 6000, about 1400 tokens)

## Settings

All of them are env vars, set in `docker-compose.yml`:

- `USERS` how many users at the same time (default 2)
- `THINK_TIME` average seconds between requests (default 8)
- `DURATION` how long to run in seconds, 0 means until stopped (default 600)
- `SEED` makes the run repeatable
- `LOG_FILE` where the log goes (default `/logs/client.jsonl`, which is `./logs` on my machine)

## Log format

One JSON object per line. The fields: start and end time, user, session number, endpoint, whether it was streaming, status, latency in ms, prompt and output token counts from Ollama (`prompt_eval_count`, `eval_count`), and `label: benign`.

## Run

```bash
./scripts/run-traffic.sh
DURATION=300 USERS=3 SEED=1 ./scripts/run-traffic.sh
```
