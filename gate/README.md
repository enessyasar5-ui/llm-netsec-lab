# gate

My own fix for what the experiments showed: the nginx rate limit counts requests, but on an LLM server the cost is in the tokens. The gate sits in the same place as nginx (in front of ollama) and looks at what a request is going to cost **before** it runs.

Clients use it with `TARGET=http://gate:8000`, the same way they use the rate limit.

## What it does with a request

1. Only the chat endpoints get through (`/api/chat`, `/api/generate`, `/api/embed`, `/api/tags`, `/api/show`), everything else gets 403, like in nginx.
2. It puts an upper limit on what the request asks for. No `num_predict` (or more than 512) becomes 512, and `num_ctx` above 4096 becomes 4096. Without this, "write until you're done" has no end.
3. It guesses the cost: input tokens (characters / 4) plus 5 x the most output tokens it can write. Output counts 5 times because in my lab writing one token took about 20 ms and reading one about 3.5 ms.
4. Every IP has a budget (a token bucket): 12000 units at most, and it fills up again by 12000 per minute. If the guess fits, it's taken out and the request goes to ollama. When the answer is done, ollama says how many tokens it really used, and the difference goes back into the budget.
5. If it doesn't fit: in `shadow` mode it only writes `would_reject` into the log and lets it through. In `enforce` mode it answers 429 with a `Retry-After` saying how long to wait.

Shadow is the default on purpose. First I want to see how many normal requests it would have rejected, then turn it on.

Every decision goes to `logs/gate/decisions.jsonl` (guess, real counts, what it changed, budget left).

## Settings

- `GATE_MODE` shadow or enforce (default shadow)
- `GATE_BUDGET` and `GATE_REFILL` the budget and how much comes back per minute (default 12000 / 12000)
- `GATE_MAX_OUTPUT` and `GATE_MAX_CTX` the upper limits (default 512 / 4096)

The default numbers are a first guess, not tuned yet.

## First test (not the real experiment yet)

Enforce mode, 2 normal users and 1 heavy user through the gate, and the resource attack after 30 s:

- no normal or heavy request was rejected
- the upper limits alone made the attack a lot cheaper: `num_predict 2000` became 512, and with `num_ctx` at 4096 ollama itself cut the attacker's ~9000 token prompt to about 2050 tokens
- but the budget didn't stop the attacker. Its 4 requests came one after another, and the budget filled up again in between. 12000 per minute is too much for this attack
- the guess is off both ways: short chats have about 27 more tokens than I guess (the chat template ollama adds), and the attacker's guess was 9000 when ollama really read 2050, because of the cutting

## Known problems

- The cutting is silent. A real user with a very long text also gets it cut without knowing.
- The budget is in memory, so it's gone when the gate restarts, and it only works with one process.
- Users are told apart by IP, same as nginx. Many people behind one IP share one budget.
- Normal users still wait behind an expensive request that was let through. That's the next step (a priority line where cheap requests go first).
