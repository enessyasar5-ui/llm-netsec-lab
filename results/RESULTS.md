# Results

## Repeated runs (10 December 2026)

The first round below was one run per scenario, which is an anecdote and not a result. So I ran everything again: 5 seeds (1 to 5), and each one with Ollama working on 1, 2 or 4 requests at the same time (`OLLAMA_NUM_PARALLEL`). That's 90 runs, about 8 hours overnight, with `./scripts/run-repeats.sh`. The table is from `analysis/repeats.py`, mean over the 5 seeds and in brackets the lowest and highest.

Only parallel 1 here (that's what Ollama picked by itself in all my earlier runs), the full table with 2 and 4 is in [repeats.md](repeats.md):

| run | user p50 s | user p95 s | attacker ok | attacker 429 | attacker tokens | first alert s |
|---|---|---|---|---|---|---|
| no attack, no limit | 2.45 (2.22-2.61) | 3.34 (2.63-4.06) | - | - | - | - |
| no attack, rate limit | 2.51 (2.38-2.56) | 3.68 (3.15-4.45) | - | - | - | - |
| flood, no limit | 6.4 (5.55-6.75) | 8.76 (7.15-9.48) | 749 (691-861) | 0 | 30495 | 2.0 (1.84-2.47) |
| flood, rate limit | 3.28 (3.1-3.4) | 5.62 (4.17-6.91) | 200 | 67528 | 8139 | 0.44 (0.42-0.48) |
| resource, no limit | 39.5 (29.77-47.03) | 56.11 (44.83-68.12) | 4 | 0 | 15363 | 15.09 (15.01-15.17) |
| resource, rate limit | 39.07 (29.08-50.95) | 84.15 (61.6-107.87) | 4 | 0 | 15931 | 64.55 (37.92-101.0) |

What holds up:

- The resource attack is still the worst by far: about 16 times the normal wait, in every seed. The rate limit doesn't change it at all (39.5 vs 39.1 s), it never rejected one of the 4 requests.
- The rate limit against the flood also holds: the users' median halves (6.4 to 3.3 s) and the 5 runs barely move.
- Parallel 2 and 4 don't save the users. During the resource attack the median was 39 to 45 s with any setting. More parallel only let the flood get more done (749, 1055 and 1482 requests for 1, 2 and 4), because the requests still share the same 8 CPU threads.
- Suricata's first alert on the resource attack without nginx came after 15.0 to 15.3 s in all 30 runs. Something that exact is a timer, not my rules. That's what I'll look into next.

What changed: the first round said "about 2 minutes instead of 3 seconds". That night the laptop was on battery (the battery report shows it unplugged from 21:12 until it went to sleep at 8 % at 05:26), and Windows slows the CPU down on battery. The same 2000 token answer took 88 to 105 s then and 46 to 53 s now. So the 2 minutes were real for that night, but not a fair number. The plugged-in median is about 40 s. The idea stays the same, but the number is smaller and the first round below should be read with this in mind.

## First round (7 December 2026, one run each, on battery)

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
