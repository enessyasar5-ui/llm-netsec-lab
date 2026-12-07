# ratelimit

A classic rate limit in front of Ollama, done with nginx. This is what most APIs use: every client IP gets N requests per minute, and above that the answer is `429 Too Many Requests` and the request never reaches the server.

I added it to have something to compare against. My guess was that it would stop the flood (lots of requests) but not the resource attack (very few, very expensive requests), because it counts requests and doesn't know what a request costs.

## How it's set up

- image `nginxinc/nginx-unprivileged`, which runs nginx without root. I also run it as my own user id so it can write its log into `./logs`.
- `nginx.conf.template`: the nginx image fills in `${RATE}` and `${BURST}` from `docker-compose.yml` when it starts. Defaults are 60 requests per minute per IP with a burst of 20.
- `limit_req ... nodelay`: the 20 burst requests go through right away, the rest get 429 instead of waiting in a queue.
- `proxy_buffering off`, so streamed answers still arrive token by token, and long timeouts (900 s), because a long answer on CPU takes minutes.
- one JSON line per request in `access.jsonl`, including whether the rate limit passed or rejected it.

Clients use it when `TARGET=http://ratelimit:8080`, otherwise they talk to Ollama directly:

```bash
TARGET=http://ratelimit:8080 ATTACK=flood ./scripts/run-attack.sh
```

## Endpoint allowlist

Added after the first experiments: nginx only forwards the endpoints a chat app uses (`/api/chat`, `/api/generate`, `/api/embed`, `/api/tags`, `/api/show` and the `/v1/...` OpenAI-style ones). Everything else gets `403` and never reaches Ollama. That's the classic answer to the admin attack: in a test through nginx, copy, create, delete, pull, version, ps and `/` were all rejected, while the normal users didn't notice anything. It doesn't change the experiment results, since flood and resource only use `/api/generate`.

## Limits

The rate is per IP. All normal users in my client share one container, so for nginx they're one IP. That's fine here (they're far below 60/min together), but it's the usual problem with IP-based limits: people behind the same NAT share a limit, and an attacker with many IPs gets many limits.

Results: [results/RESULTS.md](../results/RESULTS.md).
