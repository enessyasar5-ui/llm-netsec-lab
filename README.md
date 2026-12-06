# llm-netsec-lab

My lab for detecting network attacks against an LLM inference server.

Work in progress. The server, the normal users and the first three attacks work; Suricata is next. I'll update this file as I go.

## The idea

Most LLM security stuff I've read is about the model: prompt injection, jailbreaks and so on. I got more curious about the server the model runs on. When I set up Ollama for the first time, I noticed it just listens on a port. There's no password, and the same API that answers prompts can also list, download and delete models. Every request also costs a lot of CPU/GPU time.

So my question is: what do attacks on that server look like in the network traffic, and can a normal open source IDS like Suricata catch them?

## What I want to test

- scanning the server and finding its API endpoints
- using the management endpoints without permission (listing, pulling or deleting models)
- flooding it with requests or huge prompts to slow it down

I'm not looking at prompt injection or jailbreaks here. That's a different topic.

## Setup

Everything runs in Docker on my laptop (Windows + WSL), on a separate Docker network:

```
client   --normal requests-->  llm-server (Ollama, small model)
attacker --attack scripts--->       |
                                 sensor (Suricata) -> alerts
```

- **llm-server**: Ollama running a small model on CPU
- **client**: a script that sends normal requests, so I have something to compare against
- **attacker**: one script for each attack
- **sensor** (not built yet): Suricata with my own rules. It shares the llm-server's network so it sees the same traffic

Each folder has its own README that explains what's in it and why: [client](client/README.md), [attacker](attacker/README.md), [scripts](scripts/README.md).

## What I've seen so far

On an LLM server the cost of a request depends on how many tokens it has to read and write, not on how many requests come in. A first quick test already showed this: 121 short requests in 20 seconds slowed things down a bit, but just 2 requests with a ~5000 token prompt made a normal short question wait 34 and 49 seconds instead of 0.3. Details in the [attacker README](attacker/README.md#first-numbers-rough).

That's why I want to measure two things: how much classic tools (Suricata, and a normal "N requests per minute" rate limit) catch, and what they miss. After v1, the next step is trying my own fix for what they miss: a gate in front of the model that decides by token cost instead of request count.

## Plan

Goal: v1 by mid-January 2027.

- [x] repo + this README
- [x] get Ollama running in Docker
- [x] client with normal traffic
- [x] attacker container + recon, flood and resource attacks
- [ ] admin attack (management endpoints without permission)
- [ ] Suricata + rules
- [ ] a classic request-count rate limit to compare against
- [ ] run everything and write down what got detected and what didn't
- [ ] write up the results

## Running it

You need Docker (I use Docker Desktop with WSL 2). No GPU needed, the model runs on CPU.

```bash
docker compose up -d          # start the server
./scripts/pull-model.sh       # download the models (once, ~450 MB)
./scripts/smoke-test.sh       # check that it answers
./scripts/run-traffic.sh      # normal users chatting for 10 minutes
ATTACK=all ./scripts/run-attack.sh   # run every attack
```

Normal traffic is logged to `logs/client.jsonl` with the label `benign`, attacks to `logs/attacker.jsonl` with the label `attack`. The settings for both are in the folder READMEs.

The server's port is only published on `127.0.0.1`, so only my own machine can reach it. Stop everything with `docker compose down`.

## Note

The attack scripts are only meant for this lab, against my own containers.

I'm still learning Docker and Linux, so I'll also write down the problems I run into and how I fixed them.
