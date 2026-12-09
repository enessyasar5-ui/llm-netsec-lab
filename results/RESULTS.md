# Results

First full run of the experiments, 7 December 2026. Everything here comes from `./scripts/run-experiments.sh` and `./scripts/analyze.sh`; the raw logs stay on my machine (`results/runs/`, not in git).

## Setup

Six runs, one after the other on the same laptop (8 CPU threads, no GPU, qwen2.5:0.5b):

- three scenarios: **no attack**, **flood** (20 parallel short requests for 3 minutes) and **resource** (4 expensive requests one after the other: 2 with a ~5000 token prompt, 2 that make the model write 2000 tokens)
- each one **without** a rate limit (everyone talks to Ollama directly) and **with** the nginx rate limit (60 requests per minute per IP, burst 20)

In every run the normal users (2 users, same seed every time, so they do the same things) start first, the attack starts after 60 seconds, and the users stop after 5 minutes. Suricata listens the whole time. The numbers for the users are for their chat/generate requests that started while the attack was running (for "no attack": the same part of the run).

## The numbers

| run | user p50 | user p95 | user TTFT p95 | user errors | attacker ok / 429 | attacker tokens | alerts on attacker | false alarms | first alert |
|---|---|---|---|---|---|---|---|---|---|
| no attack, no limit | 3.07 s | 3.5 s | 0.27 s | 0/28 | - | - | 0 | 0 | - |
| flood, no limit | 13.46 s | 19.62 s | 13.72 s | 0/15 | 349 / 0 | 14236 | 1 | 0 | 2.35 s |
| resource, no limit | 129.87 s | 161.9 s | 156.07 s | 0/4 | 4 / 0 | 16262 | 12 | 0 | 15.19 s |
| no attack, rate limit | 3.16 s | 5.97 s | 2.74 s | 0/28 | - | - | 0 | 0 | - |
| flood, rate limit | 7.97 s | 19.22 s | 11.73 s | 0/17 | 201 / 26022 | 8197 | 18 | 0 | 0.56 s |
| resource, rate limit | 107.15 s | 109.82 s | 106.13 s | 0/4 | 4 / 0 | 15375 | 12 | 0 | 106.17 s |

(p50 = median, p95 = the slowest 5%. TTFT = time until the first word of a streamed answer shows up. "first alert" = seconds from the attacker's first request to Suricata's first alert about the attacker.)

![latency](latency.png)

![resource timeline](timeline-resource.png)

## What I see in it

**The resource attack is by far the worst, and the rate limit does nothing against it.** Four requests made a normal chat request take about 2 minutes instead of 3 seconds. In the 4 minutes the users kept going after the attack started, they could only send 4 chat/generate requests, against 28 in the same 4 minutes without an attack, because each one waited so long. nginx let all 4 attack requests through, because 4 requests is far under 60 per minute. (The bars for "resource" are a bit lower with the rate limit, but that's not the rate limit: it rejected nothing. With only 4 user requests per run, the difference is just timing.)

**Tokens show why.** The flood needed 349 requests to burn ~14,000 tokens. The resource attack burned ~16,000 tokens with 4 requests, about 4,000 tokens per request against 40. A limit that counts requests sees the flood as the big attack and the resource attack as almost nothing, and it's the other way round.

**The rate limit helps against the flood, but only partly.** nginx rejected 26,022 flood requests with 429 and let 201 through (60 per minute for 3 minutes plus the burst of 20, so it did exactly what it's configured to do). The users' median went from 13.5 s to 8.0 s, but the slowest 5% stayed around 19 s, because those 201 requests still run on the model. The normal users never got a 429 themselves.

**Suricata caught every attack.** It also never alerted on the normal users, but I don't count that as a result: I wrote the rules knowing exactly what my fake users send, so of course they don't trip them (more on that in the limits below). And even for the attacks:

- The flood rule (30+ requests in 10 s from one IP) only fired once without the rate limit. The server was so slow that the flood couldn't send requests fast enough: 20 requests in flight, each waiting ~10 s, is about 2 per second. The attack slows itself down below my threshold while still hurting the users. With the rate limit, the 429s came back instantly, so the attacker sent much faster and the rule fired 18 times.
- The cost rules (big body, 1000+ output tokens, num_ctx, raw) flagged every resource request, but late. Without the rate limit the alert came about 15 s after each request started; through nginx, the alert on the attacker's own connection came only when the request was finished (106 s). By then the server had already done the work. The ~15 s looks like a timer inside Suricata's stream handling, not like something in my rules; I haven't found which setting yet.
- An IDS only watches. Even a perfect alert doesn't stop the request.

**So, for my main question:** the classic tools see something, but not the right thing at the right time. Counting requests (nginx, and Suricata's flood rule) stops lots of cheap requests and misses a few expensive ones. Reading the request (Suricata's cost rules) finds the expensive ones, but too late and without blocking. What's missing is a check that estimates the cost of a request **before** it reaches the model and can say no. That's the next step after v1.

## Limits of these results

- One run per scenario, on CPU, on a laptop. The exact seconds would be different on other hardware; with a GPU everything is faster but the cost per token still adds up the same way.
- During the resource attack the users only finished 4 requests per run, so p50/p95 there come from 4 values.
- The TTFT p95 without an attack (0.27 s vs 2.74 s) comes from the two slowest of ~30 requests. The medians are the same (~0.12 s), so I don't read anything into that difference.
- My Suricata thresholds fit my own fake users. Real users can send long prompts and ask for long answers, so the cost rules would have false alarms on a real system.
- Everything is plain HTTP. With TLS, Suricata couldn't read the requests and only the connection-based rules would work.
- The rate limit is per IP; an attacker with many IPs would get many limits.
