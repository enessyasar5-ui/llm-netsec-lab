# gate

My own fix for what the experiments showed: the nginx rate limit counts requests, but on an LLM server the cost is in the tokens. The gate sits in the same place as nginx (in front of ollama) and looks at what a request is going to cost **before** it runs.

Clients use it with `TARGET=http://gate:8000`, the same way they use the rate limit.

## What it does with a request

1. Only the chat endpoints get through (`/api/chat`, `/api/generate`, `/api/embed`, `/api/tags`, `/api/show`), everything else gets 403, like in nginx.
2. It puts an upper limit on what the request asks for. No `num_predict` (or more than 512) becomes 512, and `num_ctx` above 4096 becomes 4096. Without this, "write until you're done" has no end.
3. It guesses the cost: input tokens plus 5 x the most output tokens it can write. Output counts 5 times because in my lab writing one token took about 20 ms and reading one about 3.5 ms. Input tokens are characters / 4, plus 30 for the chat template ollama wraps around every chat (not for `raw` requests), and never more than `num_ctx`, because ollama doesn't read more than that anyway.
4. Every IP has a budget (a token bucket): 7600 units at most, and it fills up again by 7600 per minute. If the guess fits, it's taken out and the request goes to ollama. When the answer is done, ollama says how many tokens it really used, and the difference goes back into the budget.
5. If it doesn't fit: in `shadow` mode it only writes `would_reject` into the log and lets it through. In `enforce` mode it answers 429 with a `Retry-After` saying how long to wait.

Shadow is the default on purpose. First I want to see how many normal requests it would have rejected, then turn it on.

Every decision goes to `logs/gate/decisions.jsonl` (guess, real counts, what it changed, budget left).

## The line (off by default)

Ollama works on one request at a time, so a short chat can end up waiting behind a row of huge ones. With `GATE_QUEUE=on` the gate keeps the line itself and gives ollama one request at a time:

- the one with the lowest guessed cost goes next, same cost means first come first served
- after 60 s of waiting a request goes next no matter what it costs, so a long summary can't be stuck forever
- it can't stop a request that already started, so you can still wait behind one expensive request
- someone who hangs up while waiting is taken out of the line

Measured with 5 runs per setting (see `results/RESULTS.md`): when the attacker sends its 4 requests at once, the users' median wait went from 26.9 s to 7.1 s. One after another it went from 9.7 s to 5.6 s, which I didn't expect and can't explain yet. `RESOURCE_CONCURRENCY=4` sends the attack requests all at once.

## Settings

- `GATE_MODE` shadow or enforce (default shadow)
- `GATE_BUDGET` and `GATE_REFILL` the budget and how much comes back per minute (default 7600 / 7600, where they come from is below)
- `GATE_MAX_OUTPUT` and `GATE_MAX_CTX` the upper limits (default 512 / 4096)
- `GATE_QUEUE` off or on (default off)

## First test (not the real experiment yet)

Enforce mode, 2 normal users and 1 heavy user through the gate, and the resource attack after 30 s:

- no normal or heavy request was rejected
- the upper limits alone made the attack a lot cheaper: `num_predict 2000` became 512, and with `num_ctx` at 4096 ollama itself cut the attacker's ~9000 token prompt to about 2050 tokens
- but the budget didn't stop the attacker. Its 4 requests came one after another, and the budget filled up again in between. 12000 per minute is too much for this attack
- the guess is off both ways: short chats have about 27 more tokens than I guess (the chat template ollama adds), and the attacker's guess was 9000 when ollama really read 2050, because of the cutting

## Fixing the guess

Before the real measurement I sent requests of known sizes through the gate and compared the guess with what ollama said it read. Two things came out:

- "hi" alone is 30 tokens. Qwen's chat template adds its own system prompt to every request, so now the guess adds 30. With `raw: true` there's no template and that's also what I measured.
- When a prompt is longer than `num_ctx`, ollama cuts it to about half of `num_ctx` (2050 with 4096, 1026 with 2048). Without `num_ctx` in the request it uses 4096 here. So now the guess is never more than `num_ctx`. I didn't use "half" in the guess on purpose: close to the limit my character count can be off, and then "half" would guess too low. `num_ctx` is always safe.

## Measuring it in shadow mode (step 3)

Shadow mode, 2 normal users and 1 heavy user for 10 minutes, the resource attack after 90 s, then a 2 minute flood (20 at once). Raw logs in `results/runs/gate-shadow/` (not in git), the numbers come from:

```bash
python3 gate/shadow_report.py results/runs/gate-shadow 12000 12000 7600 7600 6000 3000
```

How good the guess is now (guess / real, 1.00 is exact):

- normal chats: median 1.02 for the cost, between 0.85 and 1.24 for the input
- heavy user: 1.06
- flood: 1.01
- resource attack: 1.73. Its long prompts are guessed at 4096 (num_ctx) but ollama read 2050, so it gets charged about double until the real count comes back. That's the safe direction. Its "count further" prompt is guessed 4 times too low (numbers are about one token per character, not four), but there the output is almost all of the cost, so the cost guess was still right (0.99).

How I picked the budget. I wrote the rule down before trying numbers, so I don't just pick what makes the attack look bad: in any 60 s a bucket lets through at most budget + refill. The busiest 60 s of the client container were 12707 (guessed cost). Plus 20% is about 15200, split evenly: 7600 budget, 7600 per minute.

What different numbers would have done in this run (ok / rejected):

- 12000 / 12000: attacker 338 / 0, client 71 / 0
- 7600 / 7600: attacker 269 / 69, client 71 / 0
- 6000 / 3000: attacker 107 / 231, client 53 / 18

So with 7600 no normal request would have been rejected and about a fifth of the flood would have been. But none of the 4 resource requests would have been rejected. And that's the most interesting part of this step: after the upper limits, one resource request costs about 2650, so 4 of them in 87 s are less per minute than my 2 normal users together (up to ~9500 a minute). A per-IP budget can't tell them apart. The upper limits did the real work against the resource attack. The users' median wait during it was 18 s (4 s before), not the 2 minutes from the experiments without the gate.

So the budget mainly helps against the flood, which nginx already handles. Against a few expensive requests the next step (priority) matters more than the budget.

One more thing that makes the numbers worse than they should be: all 3 users of the client container have the same IP, so in the gate they're one user with one budget. The budget is really for 3 people.

## Known problems

- The cutting is silent. A real user with a very long text also gets it cut without knowing.
- The budget is in memory, so it's gone when the gate restarts, and it only works with one process.
- Users are told apart by IP, same as nginx. Many people behind one IP share one budget (in my lab too, see above).
- One shadow run. The 20% and the 7600 come from a single 10 minute run of fake users, so they're a starting point, not a real setting.
- Without the line (the default) normal users still wait behind expensive requests that were let through.
- With `stream: false`, if someone hangs up after their request has started, the gate doesn't notice and ollama finishes the answer for nobody. Everyone in the line waits for it.
