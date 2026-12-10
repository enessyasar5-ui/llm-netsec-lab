# llm-netsec-lab

[![ci](https://github.com/enessyasar5-ui/llm-netsec-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/enessyasar5-ui/llm-netsec-lab/actions/workflows/ci.yml)

A home lab about one problem: on an LLM server the cost of a request is in its **tokens**, not in the number of requests, so the usual defences that count requests (rate limits, IDS thresholds) miss the few expensive requests that do the most damage. The lab shows this with numbers and then tries to fix it.

Work in progress, but the main parts run: the server, normal users, four attacks, Suricata with my own rules, a classic rate limit, and a first full round of experiments. Results are in [results/RESULTS.md](results/RESULTS.md).

## The idea

Most LLM security stuff I've read is about the model: prompt injection, jailbreaks and so on. I got more curious about the server the model runs on. When I set up Ollama for the first time, I noticed it just listens on a port. There's no password, and the same API that answers prompts can also list, download and delete models. And every request costs CPU/GPU time in proportion to its tokens, which a request counter never sees.

So my question is: against a self-hosted LLM server, what do these attacks look like, how far do the classic tools (an IDS like Suricata, a request-count rate limit) get, and what do they miss?

## This is a known problem

I didn't find anything new here. People already know that a request limit counts requests and not what they cost. OWASP has it in its Top 10 for LLM apps as LLM10:2025 Unbounded Consumption (it used to be called Model Denial of Service), and when someone runs up your bill on a paid API it even has a name, Denial of Wallet. There are also products that already limit by tokens in front of a model, like Kong AI Gateway, Azure API Management and Cloudflare AI Gateway.

What I couldn't find was a small lab you can run yourself that measures this on a real inference server and puts a request-counting limit next to one that looks at the cost. That's what this repo is for. v1 is the measurement. The token-aware gate is the part I'm trying to add myself. Its first version is in [gate/](gate/README.md) and I'm still measuring and tuning it.

## What I want to test

- scanning the server and finding its API endpoints
- using the management endpoints without permission (listing, pulling or deleting models)
- flooding it with requests or huge prompts to slow it down

I'm not looking at prompt injection or jailbreaks here. That's a different topic.

## Setup

Everything runs in Docker on my laptop (Windows + WSL), on a separate Docker network:

```
client   --normal requests-->  ratelimit (nginx) --> llm-server (Ollama, small model)
attacker --attack scripts--->      (optional)
          \___________ all of it seen by: sensor (Suricata) -> alerts
```

- **llm-server**: Ollama running a small model on CPU
- **client**: a script that sends normal requests, so I have something to compare against
- **attacker**: one script for each attack (recon, admin, flood, resource)
- **ratelimit**: nginx in front of Ollama, max 60 requests per minute per IP. Clients use it when `TARGET=http://ratelimit:8080`, otherwise they go to Ollama directly
- **sensor**: Suricata with my own rules, listening on the Docker network's bridge so it sees every container
- **monitoring** (optional): my own small exporter + Prometheus + Grafana, a live dashboard of requests, 429s and alerts

Each folder has its own README that explains what's in it and why: [client](client/README.md), [attacker](attacker/README.md), [sensor](sensor/README.md), [ratelimit](ratelimit/README.md), [monitoring](monitoring/README.md), [scripts](scripts/README.md).

How all of this maps to a cloud setup (VPC, security groups, flow logs, WAF rate limits) and why the cloud's classic controls have the same blind spot: [docs/cloud-mapping.md](docs/cloud-mapping.md).

## What I found

On an LLM server the cost of a request depends on how many tokens it has to read and write, not on how many requests come in. The experiments show what that means for the classic tools:

These are the medians of 5 runs per setting (different seeds), on my laptop plugged in:

- **4 expensive requests** made a normal chat request take about **40 seconds instead of 2.5** (the 5 runs were between 30 and 47 s). The rate limit let all 4 through every time, because 4 requests is nothing for a rule that counts requests. My first single run said 2 minutes, but the laptop was on battery that night and ran about half as fast, so I don't use that number anymore.
- A flood of hundreds of cheap requests (750 in 3 minutes) burned about twice as many tokens as those 4 requests. Against that the rate limit did help, the same way in all 5 runs: the users' median went from 6.4 s to 3.3 s.
- It's not just because Ollama answers one request at a time. With 2 or 4 requests at the same time it looked the same (39 to 45 s during the resource attack), because they all share the same CPU.
- **Suricata** flagged every attack. It could even see the expensive requests (huge body, asking for 2000 tokens), because Ollama speaks plain HTTP. But the alert came 15 seconds after the request started (15.0 to 15.3 s in all 15 runs without nginx, so it looks like a fixed timer), through nginx only after the request was finished, and an IDS doesn't block anything anyway.

![every run](results/repeats-latency.png)

Every dot is one run (5 seeds each), the bar is the mean. More charts, the raw data and how to check the numbers yourself are in [results/RESULTS.md](results/RESULTS.md).


So the classic tools either count the wrong thing (requests instead of tokens) or see the right thing too late. The next step after v1 is my own fix for that: a gate in front of the model that estimates what a request will cost **before** it runs and can refuse it.

## Plan

Goal: v1 by mid-January 2027.

- [x] repo + this README
- [x] get Ollama running in Docker
- [x] client with normal traffic
- [x] attacker container + recon, flood and resource attacks
- [x] admin attack (management endpoints without permission)
- [x] Suricata + rules
- [x] a classic request-count rate limit to compare against
- [x] run everything and write down what got detected and what didn't
- [x] first write-up of the results
- [x] more runs per scenario (5 seeds, and Ollama handling 1, 2 or 4 requests at once)
- [ ] a bigger model (qwen2.5:1.5b) to check the numbers hold
- [ ] the token-aware gate (first version is in, now measuring it)

## Running it

You need Docker (I use Docker Desktop with WSL 2). No GPU needed, the model runs on CPU.

```bash
./scripts/start-lab.sh        # start ollama, the rate limit and suricata
./scripts/pull-model.sh       # download the models (once, ~450 MB)
./scripts/smoke-test.sh       # check that it answers
./scripts/run-traffic.sh      # normal users chatting for 10 minutes
ATTACK=all ./scripts/run-attack.sh   # run every attack

./scripts/run-experiments.sh  # all six experiment runs, ~40 minutes
./scripts/analyze.sh          # tables and charts in results/
./scripts/start-monitoring.sh # optional live dashboard on http://127.0.0.1:3000
```

Normal traffic is logged to `logs/client.jsonl` with the label `benign`, attacks to `logs/attacker.jsonl` with the label `attack`, Suricata's alerts to `logs/suricata/eve.json` and nginx to `logs/nginx/access.jsonl`. The settings are in the folder READMEs.

Ollama's port is only published on `127.0.0.1`, so only my own machine can reach it. Stop everything with `docker compose down`.

## Hardening and secure mode

Every container runs with as little as possible: all Linux capabilities dropped (`cap_drop: ALL`) and only the ones a service really needs added back, `no-new-privileges`, read-only file systems where the program doesn't need to write (client, attacker, nginx, analysis), and memory limits so the lab can't eat my laptop's RAM. Nothing runs as root except Ollama itself, and even Ollama has no capabilities. Suricata needs a few capabilities at start to switch to its own user and keeps only the three it needs for capturing packets (`NET_ADMIN`, `NET_RAW`, `SYS_NICE`); I checked that in `/proc/1/status` inside the container.

nginx also only lets through the endpoints a chat app needs (`/api/chat`, `/api/generate`, `/api/embed`, `/api/tags`, `/api/show` and the OpenAI-style `/v1/...` ones). Copy, create, delete, pull, push, version and ps get `403`. When I ran the admin attack through nginx, every one of its management requests was rejected.

There's also a **secure mode** (`docker-compose.secure.yml`) that splits the network in two:

```bash
docker compose -f docker-compose.yml -f docker-compose.secure.yml up -d --wait
```

Users, attacker and nginx are on a `front` network, Ollama is on a `back` network, and only nginx is on both. Both networks are internal (no internet), and Ollama's port isn't published on my machine anymore. I tested it: from the attacker container, `llm-server:11434` doesn't even resolve, its IP isn't reachable, the internet isn't reachable, and only `ratelimit:8080` works. Suricata then listens on both bridges.

Because the back network has no internet, models have to be pulled once in the normal mode. And the experiments were run in the normal mode, because the "no rate limit" runs need the users to reach Ollama directly. The hardening settings and the endpoint allowlist were added after the experiments; they don't touch the chat/generate path the experiments measured.

## Checks on every push

GitHub Actions (`.github/workflows/ci.yml`) runs on every push, without starting Ollama or downloading a model: ruff and the tests for the analysis code, both compose files, the Suricata rules (`suricata -T`), the nginx config (`nginx -t`), the Prometheus config, hadolint on the Dockerfiles, and a Trivy scan for known vulnerable dependencies, bad Dockerfile settings and secrets. Dependabot opens a pull request when one of the pinned versions has an update.

## Note

The attack scripts are only meant for this lab, against my own containers.

I'm still learning Docker and Linux, so I'll also write down the problems I run into and how I fixed them.
