# Request flood: lots of small, cheap requests at the same time.
# Each request alone looks normal (short prompt, short answer). The attack is in
# the numbers: way more requests per second than a few real users would send.
# This is the kind of attack a classic "N requests per minute" rate limit is made for.
import asyncio
import os
import time

import httpx

from attacks.base import Attack, register

MODEL = os.environ.get("MODEL", "qwen2.5:0.5b")
DURATION = float(os.environ.get("FLOOD_DURATION", "60"))     # seconds
CONCURRENCY = int(os.environ.get("FLOOD_CONCURRENCY", "20"))  # requests in flight at once

PROMPTS = ["hi", "hello", "what time is it?", "say ok", "test", "ping"]


@register
class Flood(Attack):
    name = "flood"
    description = f"{CONCURRENCY} parallel short requests for {DURATION:.0f}s"

    def run(self):
        asyncio.run(self.flood())

    async def flood(self):
        end = time.time() + DURATION
        # no timeout: when the server falls behind, requests just wait in its queue,
        # and how long they wait is exactly what we want to see in the log
        limits = httpx.Limits(max_connections=CONCURRENCY)
        async with httpx.AsyncClient(base_url=self.base_url, timeout=None,
                                     limits=limits) as client:
            workers = [self.worker(client, i, end) for i in range(CONCURRENCY)]
            await asyncio.gather(*workers)

    async def worker(self, client, wid, end):
        sent = 0
        while time.time() < end and not self.stop.is_set():
            sent += 1
            body = {
                "model": MODEL,
                "prompt": self.rng.choice(PROMPTS),
                "stream": False,
                "options": {"num_predict": 10},
            }
            start = time.time()
            try:
                r = await client.post("/api/generate", json=body)
                extra = {}
                if r.status_code == 200:
                    j = r.json()
                    extra = {"prompt_eval_count": j.get("prompt_eval_count"),
                             "eval_count": j.get("eval_count")}
                self.log.event("/api/generate", start, r.status_code,
                               worker=wid, n=sent, **extra)
            except Exception as e:
                self.log.event("/api/generate", start, "error",
                               worker=wid, n=sent, error=type(e).__name__)
