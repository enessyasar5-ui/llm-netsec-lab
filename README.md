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

Short version: on an LLM server what costs is the tokens, not the number of requests. And the classic tools count requests.

I ran every setup 5 times with different seeds, on my laptop plugged in, 90 runs in one night. So these aren't numbers from one lucky run.

4 expensive requests were enough to make a normal chat go from 2.5 seconds to about 40. It happened in all 5 runs, the best one was still 30 s. The rate limit let all 4 through every time, because for a rule that counts requests 4 is nothing.

The flood was the opposite. It needed around 750 requests to burn twice the tokens of those 4, and that's exactly what a rate limit is made for. It cut the users' wait in half (6.4 s to 3.3 s), same in every run. So the rate limit works, just against the wrong attack.

At first I thought maybe this only happens because Ollama answers one request at a time. So I also ran it with 2 and 4 at once. Didn't matter, still 39 to 41 s, because they all share the same CPU. More parallel only made the flood stronger.

Suricata caught every attack, and since Ollama talks plain HTTP it could even see that a request was huge. But the alert came about 15 seconds late, every single time (15.0 to 15.3 s in all 15 runs). That's too exact to be my rules, so I recorded the traffic and looked. Ollama sends a TCP keep-alive every 15 seconds on a quiet connection, and Suricata only ran the body rules when the attacker's side sent its next packet, which was the answer to that keep-alive. So the 15 seconds come from the server's keep-alive and not from a Suricata setting, and I don't know why Suricata waits for that packet. Through nginx it only alerted after the request was already done. And an IDS doesn't stop anything anyway.

![every run](results/repeats-latency.png)

Every dot is one run, the bar is the mean.

One thing I got wrong first: my first single run said 2 minutes instead of 40 s. Turned out the laptop was on battery that night and wrote about 21 tokens per second instead of 39. That's the reason I don't trust one run anymore. All the numbers, every single run, the tests, more charts and the raw data to check it yourself are in [results/RESULTS.md](results/RESULTS.md).

So the classic tools either count the wrong thing (requests instead of tokens) or see the right thing too late. That's why I'm building a gate in front of the model that guesses what a request will cost before it runs.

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
