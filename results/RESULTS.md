# Results

## The gate's line (14 December 2026)

The gate can keep a line itself and let the cheap requests go first (`GATE_QUEUE=on`, see `gate/README.md`). This is the measurement of that, and only of that: everything went through the gate in shadow mode, so the budget rejected nothing and the only difference between "off" and "on" is the order the requests go to Ollama. The gate still puts its upper limits on the requests (`num_predict` 512, `num_ctx` 4096), so the attack here is weaker than in the runs above and the numbers can't be put next to the ones without the gate.

### What I ran

- 5 conditions x 5 seeds = 25 runs: no attack, and the resource attack (the same 4 requests as before: 2 with a ~5000 token prompt, 2 that make the model write) in 4 versions: one after another (the attacker waits for each answer, like in all earlier runs) or all 4 at the same time (`RESOURCE_CONCURRENCY=4`), each with the line off and on.
- Same traffic as before: 2 normal users, the attack starts after 60 s, the users stop after 300 s. `OLLAMA_NUM_PARALLEL=1`, same machine and models as the repeated runs, plugged in.
- Started 14 December 16:39, finished 18:53, no run failed and no user request had an error. Script: `./scripts/run-queue.sh`, the table comes from `analysis/queue_runs.py`.

### The numbers

Mean of the 5 seeds, in brackets the lowest and the highest run. User numbers are for the requests that started while the attack was running (for no attack the same part of the run). Every single value is in [queue.json](queue.json), the full table is [queue.md](queue.md).

| run | user p50 s | user p95 s | user requests | attack lasted s |
|---|---|---|---|---|
| no attack | 2.31 (2.27-2.35) | 3.46 (2.53-4.03) | 32.6 | - |
| one after another, line off | 9.72 (7.21-11.02) | 18.52 (15.97-20.5) | 5.8 | 60.0 |
| one after another, line on | 5.58 (3.44-6.99) | 10.72 (7.0-14.79) | 5.6 | 40.7 |
| all at once, line off | 26.92 (20.05-34.25) | 31.78 (29.32-34.98) | 2.0 | 33.3 |
| all at once, line on | 7.12 (3.23-9.07) | 11.7 (8.38-13.95) | 5.4 | 45.2 |

The same permutation test as before (5 against 5, so the smallest p is 0.008): line off against line on, the users' median and the slowest 5% both gave p = 0.008 for both versions of the attack. Every run with the line on was better than every run with it off.

### What the numbers show

1. When the attacker sends everything at once, the line helps a lot: the users' median went from 26.9 s to 7.1 s, and the slowest 5% from 31.8 to 11.7 s. With the line off, both users were stuck behind the 4 requests the whole time (2 user requests in the whole window, against about 5 with the line on). With the line on they still wait for the one request that is already running, but not for the ones behind it.

2. The line moves the waiting to the attacker. In the same runs the attacker's requests took longer: median 25.7 s instead of 17.4 s, slowest 48.6 s instead of 34.8 s. That's what it's supposed to do, but it also means that a normal user who sends something big gets the same treatment.

3. One after another it helped too (median 9.7 to 5.6 s), and I didn't expect that. I thought there would be no difference, because when the attacker sends one request at a time there is never a row of them to jump over. I don't know why it helped. What I checked: the attacker did about the same work in both (1500 to 1900 tokens written per run, the "on" runs 8% less), so it's not just a lighter attack. What I didn't check: anything about how Ollama behaves when it gets requests one at a time instead of piled up. It's 5 runs against 5, and the ranges only just don't overlap (7.2 against 7.0), so I wouldn't build much on this one.

4. With the line on, a normal user still waits during the attack: median 5.6 to 7.1 s and the slowest 5% 10.7 to 11.7 s, against 2.3 and 3.5 s with no attack. The line can't stop a request that is already running.

### What these numbers don't show

- The line decides with the guess of the cost, and the fake users here always send `num_predict` 150. A normal request without any limit is guessed at 512 tokens and looks as expensive as the attack, so it would go to the back (60 s at most). I didn't test that.
- No "heavy" normal users (someone who pastes a long text). They would be treated like the attacker. Also not tested.
- Both normal users have the same IP, shadow mode only, one machine, one model (qwen2.5:0.5b), 4 attack requests per run, and only 2 to 8 user requests inside each attack window, so each run's median rests on very few requests.
- If someone hangs up after their request already started (and doesn't stream), the gate doesn't notice and Ollama finishes the answer for nobody. Not part of these runs.

## Repeated runs (10 December 2026)

The first round further down was one run per scenario. One run is an anecdote, not a result, and it turned out one of its numbers was off by about 3 times because of something I didn't control (the laptop was on battery, see below). So I ran everything again, more times and with more settings, and this part is the one I go by now.

### What I ran

- The same 6 runs as in the first round: 3 scenarios (no attack, flood, resource) x 2 targets (users and attacker talk to Ollama directly, or through the nginx rate limit).
- Each of them with 5 seeds (1 to 5). The seed decides what the normal users ask and when, so 5 seeds means 5 different but repeatable versions of the same traffic.
- And all of that with Ollama working on 1, 2 or 4 requests at the same time (`OLLAMA_NUM_PARALLEL`). Ollama picked 1 by itself in all my earlier runs, so I wanted to know if the results are only about Ollama's one-at-a-time queue.
- 3 x 5 x 6 = 90 runs. Every run is the same as before: 2 normal users start, the attack starts after 60 s, the users stop after 300 s. The attack is the same as before (flood: 20 at once for 3 minutes; resource: 2 requests with a ~5000 token prompt, then 2 that make the model write 2000 tokens).
- Started by Windows Task Scheduler at 00:00, finished at 08:05, no run failed. Script: `./scripts/run-repeats.sh`, code at commit 749644a.

The machine, so the numbers can be put in context: Lenovo ThinkPad, Intel Core i5-1145G7 (4 cores, 8 threads), 16 GB RAM (12 GB given to WSL 2), no GPU, plugged in the whole time, Windows 10 + WSL 2 Ubuntu, Docker 29.10.1. Ollama 0.40.19 with qwen2.5:0.5b (494M parameters, Q4_K_M, model id a8b0c5157701), Suricata 7.0.10, nginx 1.27 (60 requests per minute per IP, burst 20).

What's measured, same as in the first round: for the users, every chat/generate request that started while the attack was running (for "no attack" the same part of the run), and from those the median (p50) and the slowest 5% (p95). For the attacker how many requests got an answer, how many got 429 from nginx and how many tokens it made Ollama read and write. For Suricata the seconds from the attacker's first request to the first alert about the attacker.

### The numbers

Mean of the 5 seeds, in brackets the lowest and the highest run. Parallel 1 here, the full table with 2 and 4 is in [repeats.md](repeats.md), and every single one of the 90 runs is in [repeats-runs.md](repeats-runs.md) (also as [csv](repeats-runs.csv)).

| run | user p50 s | user p95 s | attacker ok | attacker 429 | attacker tokens | first alert s |
|---|---|---|---|---|---|---|
| no attack, no limit | 2.45 (2.22-2.61) | 3.34 (2.63-4.06) | - | - | - | - |
| no attack, rate limit | 2.51 (2.38-2.56) | 3.68 (3.15-4.45) | - | - | - | - |
| flood, no limit | 6.4 (5.55-6.75) | 8.76 (7.15-9.48) | 749 (691-861) | 0 | 30495 | 2.0 (1.84-2.47) |
| flood, rate limit | 3.28 (3.1-3.4) | 5.62 (4.17-6.91) | 200 | 67528 | 8139 | 0.44 (0.42-0.48) |
| resource, no limit | 39.5 (29.77-47.03) | 56.11 (44.83-68.12) | 4 | 0 | 15363 | 15.09 (15.01-15.17) |
| resource, rate limit | 39.07 (29.08-50.95) | 84.15 (61.6-107.87) | 4 | 0 | 15931 | 64.55 (37.92-101.0) |

![every run](repeats-latency.png)

To check which differences are real and which could just be random, I used an exact permutation test on the users' median: put the 10 values of two settings together, try all 252 ways to split them into two groups of 5, and count how often a split gives a difference at least as big as the real one. With 5 against 5 the smallest p possible is 0.008, which means every run of one side was above every run of the other. ([repeats-tests.md](repeats-tests.md))

| comparison (users' median) | A | B | A / B | p |
|---|---|---|---|---|
| resource attack vs no attack | 39.5 | 2.45 | 16.1 | 0.008 |
| flood vs no attack | 6.4 | 2.45 | 2.6 | 0.008 |
| flood: no limit vs rate limit | 6.4 | 3.28 | 1.95 | 0.008 |
| resource: no limit vs rate limit | 39.5 | 39.07 | 1.01 | 0.913 |
| resource: parallel 1 vs 4 | 39.5 | 40.85 | 0.97 | 0.817 |
| flood: parallel 1 vs 4 | 6.4 | 7.38 | 0.87 | 0.008 |
| no attack: parallel 1 vs 4 | 2.45 | 2.64 | 0.93 | 0.024 |

### What the numbers show

1. Four expensive requests hurt the users about 16 times, and it's not luck. The users' median went from 2.45 s to 39.5 s, and the best of the 5 attack runs (29.8 s) was still 11 times slower than the worst run without attack (2.6 s). The slowest 5% waited about a minute.

2. Counting requests doesn't help against that at all. With the rate limit the median was 39.07 s against 39.5 s without it (p = 0.91, so no difference I can measure). nginx let all 4 attack requests through in all 15 resource runs with the limit, because 4 requests are nothing for 60 per minute. The p95 even looks worse with the limit (84 vs 56 s), but the ranges overlap a lot (62-108 vs 45-68) and it comes from only 8 to 10 user requests per run, so I don't read anything into that.

3. Against the flood the rate limit works, every time. The median halved (6.4 to 3.3 s) and the 5 runs of the two sides don't even overlap. nginx answered 67,528 requests with 429 per run on average and let exactly 200 through (60 per minute for 3 minutes plus the burst of 20, so it does exactly what it's set to).

4. The cost asymmetry holds too. The flood without limit needed 749 requests to make Ollama handle about 30,000 tokens. The resource attack got about 15,000 tokens with 4 requests, so about 3,840 tokens per request against 41. A limit that counts requests sees the flood as 190 times bigger. For the users the resource attack was 6 times worse.

5. It's not just Ollama's queue. With 2 or 4 requests at the same time the users still waited 39 to 41 s during the resource attack (parallel 1 vs 4: p = 0.82). The requests don't wait in a line anymore, but they share the same 8 CPU threads, so a long request just makes all the others slower instead of making them wait. More parallel even made the flood worse for the users (6.4 to 7.4 s, p = 0.008), because the attacker got more done: 749, 1055 and 1482 answered flood requests with 1, 2 and 4.

![parallel](repeats-parallel.png)

6. Suricata's first alert on the resource attack without nginx came after 15.0 to 15.3 s, in all 15 runs, with every parallel setting. The requests were 40 to 70 s long, so it's not the request. I recorded one run: the attacker sends the whole body in 6 ms, then it's quiet, and at 15.2 s Ollama sends a TCP keep-alive and the attacker answers. Suricata's alert has the time of that answer. When I cut the recording and played it again with suricata -r, the alert always came with the next packet from the attacker, no matter if I moved it to 5, 15 or 30 s. So the 15 s is Ollama's keep-alive (Go's default, I didn't check Ollama's code). Why Suricata waits for that packet, I don't know. One recorded run only. Through nginx it was 30 to 106 s, because then it alerts on the attacker's own connection only when the request is finished. The flood was seen after 0.3 to 2.5 s.

![alerts](repeats-alert.png)

### Why the first round said 2 minutes

The first round said a normal chat took about 2 minutes (130 s) during the resource attack. In the repeats it's about 40 s. The difference is not the seed: the laptop was on battery that night. The Windows battery report shows it was unplugged at 21:12 on 6 December, the first round ran at about 01:00, and the laptop went to sleep at 8 % battery at 05:26. On battery Windows slows the CPU down.

You can see it directly in the attacker's long_output requests, which are exactly the same request every time (51 token prompt, 2000 tokens out): on 7 December the laptop wrote 21 tokens per second (4 requests, 19-23), on 10 December 39 tokens per second (20 requests, 26-44). So it was about half as fast, and with half the speed everything waits longer and the queue gets worse, which is enough to explain most of the jump from 40 s to 130 s (the first round was also only one run with one seed).

![speed](repeats-speed.png)

So the 130 s was real for that night but not a fair number, and I don't use it anymore. From now on all runs are plugged in, and I'll keep checking the write speed as a sanity check.

### What these numbers don't show

- It's one laptop and one very small model on CPU. With a GPU everything is a lot faster. The ratio (one expensive request against many cheap ones) should stay, because it comes from the tokens, but I haven't measured it on a GPU or with a bigger model.
- The normal users are my own script with 2 users. Real users send other things.
- During the resource attack the users only finish 8 to 10 requests per run, so a single run's p95 is almost the slowest request. That's why I look at 5 runs.
- 5 runs per setting is enough to see the big differences (16x, 2x) but not small ones. Where p is above 0.05 I say "can't tell", not "no effect".
- Suricata's rules are mine and fit my own attack scripts. The timing finding (15 s) depends on the server's keep-alive and on how Suricata handles the request, not on my rules, but the "it caught every attack" part would look different against an attacker who knows the rules.

### Checking the numbers yourself

Everything in this section comes from scripts in the repo, nothing is typed in by hand. The raw data of all 90 runs plus the 6 runs of the first round is in the release [data-2026-12-10](https://github.com/enessyasar5-ui/llm-netsec-lab/releases/tag/data-2026-12-10) (`repeats-raw.tar.gz`, 18 MB, sha256 `fd2e88a02fe3bd81723a3359020abd3b73fad2b6c44b66b030d43b06b3e891f9`). It has meta.json, the users' and the attacker's logs and Suricata's alerts for every run. Left out are Suricata's flow/stats events and the nginx logs (together about 2 GB), the analysis doesn't use them.

```bash
mkdir -p logs/check && tar -C logs/check -xzf repeats-raw.tar.gz
docker compose --profile analysis run --rm analysis python analysis/repeats.py logs/check
```

I checked it: the tables, the csv and the charts that come out of the archive are byte for byte the same as the ones here. To run the whole thing again: `./scripts/run-repeats.sh` (about 8 hours, plugged in).

### Where this sits next to existing work

None of this is a new attack and none of it is a new idea:

- That a request limit doesn't see the cost of a request is OWASP LLM10:2025 Unbounded Consumption.
- Making a model write as long as possible is studied a lot, for example Engorgio ([arXiv 2412.19394](https://arxiv.org/abs/2412.19394)), AutoDoS ([arXiv 2412.13879](https://arxiv.org/abs/2412.13879)) and ThinkTrap ([arXiv 2512.07086](https://arxiv.org/abs/2512.07086)). My attacks are much simpler than those.
- Attacking the serving scheduler instead of the model is [arXiv 2602.07878](https://arxiv.org/abs/2602.07878), on GPU serving frameworks.
- Sharing a server fairly by tokens instead of requests is the Virtual Token Counter ([Sheng et al., OSDI 2024](https://www.usenix.org/conference/osdi24/presentation/sheng)), with follow-ups like Equinox ([arXiv 2508.16646](https://arxiv.org/abs/2508.16646)) and FairServe ([arXiv 2411.15997](https://arxiv.org/abs/2411.15997)).
- That self-hosted Ollama servers are open on the internet in large numbers was shown by Cisco Talos, Censys and others in 2025 and 2026.

What I haven't seen is the defender's side measured with the classic tools a small team would actually put in front of a self-hosted model (an IDS and a request rate limit), with repeated runs and the raw data published. That's what this lab adds, and it's a small thing: a reproducible measurement, not a new method.

## First round (7 December 2026, one run each, on battery)

First full run of the experiments, 7 December 2026. Everything here comes from `./scripts/run-experiments.sh` and `./scripts/analyze.sh`; the raw logs stay on my machine (`results/runs/`, not in git).

### Setup

Six runs, one after the other on the same laptop (8 CPU threads, no GPU, qwen2.5:0.5b):

- three scenarios: **no attack**, **flood** (20 parallel short requests for 3 minutes) and **resource** (4 expensive requests one after the other: 2 with a ~5000 token prompt, 2 that make the model write 2000 tokens)
- each one **without** a rate limit (everyone talks to Ollama directly) and **with** the nginx rate limit (60 requests per minute per IP, burst 20)

In every run the normal users (2 users, same seed every time, so they do the same things) start first, the attack starts after 60 seconds, and the users stop after 5 minutes. Suricata listens the whole time. The numbers for the users are for their chat/generate requests that started while the attack was running (for "no attack": the same part of the run).

### The numbers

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

### What I see in it

**The resource attack is by far the worst, and the rate limit does nothing against it.** Four requests made a normal chat request take about 2 minutes instead of 3 seconds. In the 4 minutes the users kept going after the attack started, they could only send 4 chat/generate requests, against 28 in the same 4 minutes without an attack, because each one waited so long. nginx let all 4 attack requests through, because 4 requests is far under 60 per minute. (The bars for "resource" are a bit lower with the rate limit, but that's not the rate limit: it rejected nothing. With only 4 user requests per run, the difference is just timing.)

**Tokens show why.** The flood needed 349 requests to burn ~14,000 tokens. The resource attack burned ~16,000 tokens with 4 requests, about 4,000 tokens per request against 40. A limit that counts requests sees the flood as the big attack and the resource attack as almost nothing, and it's the other way round.

**The rate limit helps against the flood, but only partly.** nginx rejected 26,022 flood requests with 429 and let 201 through (60 per minute for 3 minutes plus the burst of 20, so it did exactly what it's configured to do). The users' median went from 13.5 s to 8.0 s, but the slowest 5% stayed around 19 s, because those 201 requests still run on the model. The normal users never got a 429 themselves.

**Suricata caught every attack.** It also never alerted on the normal users, but I don't count that as a result: I wrote the rules knowing exactly what my fake users send, so of course they don't trip them (more on that in the limits below). And even for the attacks:

- The flood rule (30+ requests in 10 s from one IP) only fired once without the rate limit. The server was so slow that the flood couldn't send requests fast enough: 20 requests in flight, each waiting ~10 s, is about 2 per second. The attack slows itself down below my threshold while still hurting the users. With the rate limit, the 429s came back instantly, so the attacker sent much faster and the rule fired 18 times.
- The cost rules (big body, 1000+ output tokens, num_ctx, raw) flagged every resource request, but late. Without the rate limit the alert came about 15 s after each request started; through nginx, the alert on the attacker's own connection came only when the request was finished (106 s). By then the server had already done the work. The ~15 s is Ollama's TCP keep-alive, see finding 6.
- An IDS only watches. Even a perfect alert doesn't stop the request.

**So, for my main question:** the classic tools see something, but not the right thing at the right time. Counting requests (nginx, and Suricata's flood rule) stops lots of cheap requests and misses a few expensive ones. Reading the request (Suricata's cost rules) finds the expensive ones, but too late and without blocking. What's missing is a check that estimates the cost of a request **before** it reaches the model and can say no. That's the next step after v1.

### Limits of these results

- One run per scenario, on CPU, on a laptop. The exact seconds would be different on other hardware; with a GPU everything is faster but the cost per token still adds up the same way.
- During the resource attack the users only finished 4 requests per run, so p50/p95 there come from 4 values.
- The TTFT p95 without an attack (0.27 s vs 2.74 s) comes from the two slowest of ~30 requests. The medians are the same (~0.12 s), so I don't read anything into that difference.
- My Suricata thresholds fit my own fake users. Real users can send long prompts and ask for long answers, so the cost rules would have false alarms on a real system.
- Everything is plain HTTP. With TLS, Suricata couldn't read the requests and only the connection-based rules would work.
- The rate limit is per IP; an attacker with many IPs would get many limits.
