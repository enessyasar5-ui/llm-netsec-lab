# llm-netsec-lab

My lab for detecting network attacks against an LLM inference server.

Still in the planning stage, so there's no code yet. I'll update this file as I go.

## The idea

Most LLM security stuff I've read is about the model: prompt injection, jailbreaks and so on. I got more curious about the server the model runs on. When I set up Ollama for the first time, I noticed it just listens on a port. There's no password, and the same API that answers prompts can also list, download and delete models. Every request also costs a lot of CPU/GPU time.

So my question is: what do attacks on that server look like in the network traffic, and can a normal open source IDS like Suricata catch them?

## What I want to test

- scanning the server and finding its API endpoints
- using the management endpoints without permission (listing, pulling or deleting models)
- flooding it with requests or huge prompts to slow it down

I'm not looking at prompt injection or jailbreaks here. That's a different topic.

## Setup (plan)

Everything runs in Docker on my laptop (Windows + WSL), on a separate Docker network:

```
client   --normal requests-->  llm-server (Ollama, small model)
attacker --attack scripts--->       |
                                 sensor (Suricata) -> alerts
```

- **llm-server**: Ollama running a small model on CPU
- **client**: a script that sends normal requests, so I have something to compare against
- **attacker**: one script for each attack
- **sensor**: Suricata with my own rules. It shares the llm-server's network so it sees the same traffic

## Plan

Goal: v1 by mid-January 2027.

- [x] repo + this README
- [x] get Ollama running in Docker
- [x] client with normal traffic
- [ ] attacker container + first attacks
- [ ] Suricata + rules
- [ ] run everything and write down what got detected and what didn't
- [ ] write up the results

## Running it

You need Docker (I use Docker Desktop with WSL 2). No GPU needed, the model runs on CPU.

```bash
docker compose up -d          # start the server
./scripts/pull-model.sh       # download the models (once, ~450 MB)
./scripts/smoke-test.sh       # check that it answers
./scripts/run-traffic.sh      # normal users chatting for 10 minutes
```

The client in `client/` acts like a couple of people using a chat app through the official `ollama` Python library: it lists the models, chats (streaming), sometimes calls generate, embed or show, and waits a random time between requests. Every request goes into `logs/client.jsonl` with the label `benign`, so later I can check if Suricata alerted on normal traffic. You can change it with env vars, e.g. `DURATION=300 USERS=3 SEED=1 ./scripts/run-traffic.sh` (same SEED = same run).

The server's port is only published on `127.0.0.1`, so only my own machine can reach it. Stop everything with `docker compose down`.

## Note

The attack scripts are only meant for this lab, against my own containers.

I'm still learning Docker and Linux, so I'll also write down the problems I run into and how I fixed them.
