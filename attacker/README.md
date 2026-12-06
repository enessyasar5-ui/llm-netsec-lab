# attacker

The attack side of the lab. One container, several attacks, and every request goes into `logs/attacker.jsonl` with the label `attack`. The log looks like the client's log on purpose, so later I can put both side by side and see what a detection tool caught and what it missed.

All attacks only target the lab's own Ollama container on the Docker network. Nothing here is meant to be pointed at anything else.

## How it's organized

Each attack is one file in `attacks/`. It's a class that inherits from `Attack` (in `attacks/base.py`) and has `@register` on top. `attacks/__init__.py` imports every file in the folder, so a new attack shows up just by adding a file. There's no list to keep updated by hand.

`attacker.py` reads the `ATTACK` env var and runs those attacks in order:

```bash
ATTACK=recon ./scripts/run-attack.sh
ATTACK=flood,resource ./scripts/run-attack.sh
ATTACK=all ./scripts/run-attack.sh
```

`common.py` has the shared bits: where the target is (`OLLAMA_HOST`) and the logger. Every attack gets its own random generator seeded from `SEED`, so a run can be repeated.

## The attacks so far

**recon** is what an attacker does before doing damage: look around. It does a quick TCP scan of a few common ports (ssh, web, redis, grafana and Ollama's 11434) and then calls Ollama's read-only endpoints (`/`, `/api/version`, `/api/tags`, `/api/ps`, `/api/show`). None of that breaks anything, and Ollama answers all of it without asking who you are. In the traffic it should stand out, because a normal user never tries ten ports and five endpoints in two seconds.

**flood** sends a lot of short requests at the same time (`FLOOD_CONCURRENCY`, default 20) for a while (`FLOOD_DURATION`, default 60 seconds). Each request alone looks normal: "hi", max 10 tokens back. The attack is the number of them. This is the kind of attack a normal rate limit ("max N requests per minute") is built for.

**resource** is the opposite: very few requests, but each one is expensive. On an LLM server the cost of a request depends on tokens, not on how many requests there are. It has two modes:

- `long_prompt`: a ~5000 token text to "summarize", so the cost is in reading the prompt
- `long_output`: a tiny prompt (the numbers 1 to 20) sent with `raw: true`, so the model just keeps counting until it hits the limit (`RESOURCE_MAX_TOKENS`, default 2000)

It also raises `num_ctx` (how many tokens the model keeps in view) to 8192, because Ollama's API lets the client choose that.

I first tried asking "count from 1 to 10000" for the long output. The small model only did it about half of the time; the other half it answered "Sure! 1 2 3 ... 10000" and stopped. With `raw: true` there's no chat template around the prompt, so the model just continues the list. That works most of the time, but not always: in one run a request still stopped at 384 tokens.

## First numbers (rough)

This was a quick check with a script sending a short normal question every 5 seconds. It wasn't the real experiment, just a few requests, but the difference was already big:

- no attack: the normal question took about 0.3 s
- flood, 121 requests in 20 s: the flood's own 10-token requests took about 1.7 s instead of about 0.2 s, because they queue up
- resource, only 2 long-prompt requests: the normal question took 34 s and 49 s

So two requests did far more damage than 121. A limit that counts requests would stop the flood and let the two expensive requests through. That's the main thing I want to measure properly later.

## Settings

- `ATTACK` which attacks to run (default `recon`)
- `MODEL` the model the attacks ask for (default `qwen2.5:0.5b`)
- `FLOOD_DURATION`, `FLOOD_CONCURRENCY`
- `RESOURCE_MODE` (`long_prompt`, `long_output` or both, comma separated), `RESOURCE_REQUESTS` (per mode, default 3), `RESOURCE_MAX_TOKENS`, `RESOURCE_PROMPT_WORDS` (default 5000), `RESOURCE_NUM_CTX`
- `SEED`, `LOG_FILE`

## Still to do

An `admin` attack: using the management endpoints without permission (listing, pulling, copying and deleting models).
