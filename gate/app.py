# The gate: sits in front of ollama like the nginx rate limit, but instead of counting
# requests it estimates what each request will cost in tokens BEFORE it runs, and
# keeps a token budget per user (per IP, same as nginx, so the two are comparable).
#
# GATE_MODE=shadow (default) only writes down what it would have rejected and lets
# everything through. GATE_MODE=enforce really answers 429. Shadow first, so I can see
# how many normal requests it would have hurt before it hurts anyone.
import json
import math
import os
import time

import budget
import httpx
import line
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

# same endpoints nginx lets through (without the /v1 ones, nothing here uses them)
COSTED = budget.GENERATING + budget.EMBEDDING
FREE = ("/api/tags", "/api/show")  # cheap reads, no budget


def settings_from_env():
    return {
        "upstream": os.environ.get("UPSTREAM", "http://llm-server:11434"),
        "mode": os.environ.get("GATE_MODE", "shadow"),
        "capacity": int(os.environ.get("BUDGET", "7600")),
        "per_minute": int(os.environ.get("REFILL_PER_MIN", "7600")),
        "max_output": int(os.environ.get("MAX_OUTPUT", "512")),
        "max_ctx": int(os.environ.get("MAX_CTX", "4096")),
        "log_file": os.environ.get("LOG_FILE", "/logs/gate/decisions.jsonl"),
        "queue": os.environ.get("GATE_QUEUE", "off"),
        # should be the same as ollama's OLLAMA_NUM_PARALLEL
        "slots": int(os.environ.get("GATE_SLOTS", "1")),
    }


class Answer(StreamingResponse):
    # calls on_end however the response ends. A finally inside the generator isn't
    # enough: if the user is already gone, the generator never even starts
    def __init__(self, *args, on_end, **kwargs):
        super().__init__(*args, **kwargs)
        self.on_end = on_end

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.on_end()


def create_app(upstream, mode, capacity, per_minute, max_output, max_ctx, log_file,
               transport=None, clock=time.monotonic, queue="off", slots=1):
    if mode not in ("shadow", "enforce"):
        raise ValueError(f"GATE_MODE has to be shadow or enforce, not {mode!r}")
    if queue not in ("off", "on"):
        raise ValueError(f"GATE_QUEUE has to be off or on, not {queue!r}")
    turns = line.Turns(slots, clock=clock) if queue == "on" else None
    app = FastAPI()
    budgets = budget.Budgets(capacity, per_minute, clock)
    # long timeout: a long answer on CPU can take minutes
    client = httpx.AsyncClient(base_url=upstream, transport=transport,
                               timeout=httpx.Timeout(900, connect=10))
    app.state.budgets = budgets
    app.state.turns = turns

    def write_log(entry):
        line = json.dumps(entry)
        os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)

    def settle(entry, user, reserved, last_line, start):
        # ollama puts the real token counts in its last line (or the only one)
        try:
            final = json.loads(last_line) if last_line else {}
        except ValueError:
            final = {}
        real_in = final.get("prompt_eval_count")
        real_out = final.get("eval_count")
        if real_in is not None:
            real = budget.cost(real_in, real_out)
            entry.update(real_in=real_in, real_out=real_out, real_cost=real)
            if reserved:
                budgets.give_back(user, reserved - real)
        # if the user hung up halfway there are no counts, and the estimate stays taken
        entry["duration_ms"] = round((time.time() - start) * 1000)
        entry["budget_left"] = round(budgets.current(user))
        write_log(entry)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @app.api_route("/{rest:path}", methods=["GET", "POST", "PUT", "DELETE", "HEAD"])
    async def handle(request: Request, rest: str):
        path = "/" + rest
        user = request.client.host if request.client else "unknown"
        start = time.time()
        entry = {"ts": start, "src": user, "method": request.method, "path": path, "mode": mode}

        if path not in COSTED + FREE:
            entry.update(decision="blocked_path", status=403)
            write_log(entry)
            return JSONResponse({"error": "not allowed through the gate"}, status_code=403)

        raw = await request.body()
        estimate = 0
        if path in COSTED:
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                body = None
            if not isinstance(body, dict):
                entry.update(decision="bad_json", status=400)
                write_log(entry)
                return JSONResponse({"error": "body has to be a JSON object"}, status_code=400)
            changed = budget.limit_options(body, path, max_output, max_ctx)
            est_in = budget.estimate_input_tokens(body, path, default_ctx=max_ctx)
            est_out = budget.max_output_tokens(body, path)
            estimate = budget.cost(est_in, est_out)
            entry.update(model=body.get("model"), est_in=est_in, est_out=est_out,
                         est_cost=estimate, changed=changed)
            raw = json.dumps(body).encode()

        reserved = 0
        entry["decision"] = "allow"
        if estimate:
            ok, level, wait = budgets.take(user, estimate)
            if ok:
                reserved = estimate
            elif mode == "enforce":
                entry.update(decision="reject", status=429, budget_left=round(level), retry_after=wait)
                write_log(entry)
                headers = {"Retry-After": str(math.ceil(wait))} if wait is not None else {}
                return JSONResponse({"error": "token budget used up, try again later"},
                                    status_code=429, headers=headers)
            else:
                entry["decision"] = "would_reject"

        # only chat and generate wait in the line, the rest is cheap. Ollama keeps
        # doing them one at a time anyway, the line just decides the order
        queued = turns is not None and path in budget.GENERATING
        if queued:
            waiting_since = time.time()
            my_turn = await turns.wait(estimate, request.is_disconnected)
            entry["waited_ms"] = round((time.time() - waiting_since) * 1000)
            if not my_turn:
                if reserved:
                    budgets.give_back(user, reserved)
                entry.update(decision="left_the_line", status=499)
                write_log(entry)
                return JSONResponse({"error": "client went away"}, status_code=499)

        def free_slot():
            if queued:
                turns.done()

        upstream_req = client.build_request(
            request.method, path, content=raw, params=request.query_params,
            headers={"content-type": request.headers.get("content-type", "application/json")})
        try:
            resp = await client.send(upstream_req, stream=True)
        except httpx.HTTPError as e:
            if reserved:
                budgets.give_back(user, reserved)
            entry.update(status=502, error=type(e).__name__)
            write_log(entry)
            free_slot()
            return JSONResponse({"error": "ollama not reachable"}, status_code=502)
        except BaseException:
            free_slot()
            raise
        entry["status"] = resp.status_code

        async def pass_through():
            # sends ollama's answer on line by line (that's how its streaming works)
            # and keeps the last line for the real token counts
            last = ""
            try:
                async for line in resp.aiter_lines():
                    if line.strip():
                        last = line
                    yield line + "\n"
            finally:
                await resp.aclose()
                settle(entry, user, reserved, last, start)

        return Answer(pass_through(), status_code=resp.status_code,
                      media_type=resp.headers.get("content-type"), on_end=free_slot)

    return app


# uvicorn starts it with "app:app", the tests build their own with create_app()
app = create_app(**settings_from_env())
