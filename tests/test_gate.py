# Tests for the gate with a fake ollama, so they run without docker or a model.
import json
import os
import sys

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gate"))

import budget
from app import create_app


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def fake_ollama(seen):
    # answers like ollama: a few lines, the last one has the real token counts
    def handler(request):
        seen.append((request.url.path, json.loads(request.content or b"{}")))
        lines = [{"message": {"content": "hi"}, "done": False},
                 {"done": True, "prompt_eval_count": 10, "eval_count": 20}]
        body = "".join(json.dumps(x) + "\n" for x in lines)
        return httpx.Response(200, text=body, headers={"content-type": "application/x-ndjson"})
    return handler


def make(tmp_path, mode="enforce", capacity=5000, clock=None):
    seen = []
    app = create_app(upstream="http://ollama", mode=mode, capacity=capacity, per_minute=capacity,
                     max_output=512, max_ctx=4096, log_file=str(tmp_path / "gate.jsonl"),
                     transport=httpx.MockTransport(fake_ollama(seen)), clock=clock or FakeClock())
    return TestClient(app), app, seen


def read_log(tmp_path):
    with open(tmp_path / "gate.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def chat(text, **options):
    return {"model": "qwen2.5:0.5b", "messages": [{"role": "user", "content": text}],
            "options": options}


def test_estimate_and_cost():
    # 400 characters / 4 + 1, plus the chat template
    assert budget.estimate_input_tokens(chat("x" * 400), "/api/chat") == 101 + budget.TEMPLATE_TOKENS
    # raw generate has no template
    assert budget.estimate_input_tokens({"prompt": "x" * 400, "raw": True}, "/api/generate") == 101
    assert budget.estimate_input_tokens({"prompt": ""}, "/api/generate") == 0
    assert budget.estimate_input_tokens({"input": ["ab", "cd"]}, "/api/embed") == 2
    assert budget.cost(100, 10) == 100 + 10 * budget.OUTPUT_WEIGHT


def test_estimate_never_goes_over_the_context():
    # ollama cuts a prompt that is longer than num_ctx, so the guess shouldn't be bigger
    huge = chat("x" * 40000, num_ctx=2048)
    assert budget.estimate_input_tokens(huge, "/api/chat", default_ctx=4096) == 2048
    # without num_ctx in the request the default counts
    assert budget.estimate_input_tokens(chat("x" * 40000), "/api/chat", default_ctx=4096) == 4096


def test_limits_are_put_on_requests():
    body = {"prompt": "hi", "options": {"num_ctx": 32768}}
    changed = budget.limit_options(body, "/api/generate", 512, 4096)
    assert body["options"] == {"num_predict": 512, "num_ctx": 4096}
    assert len(changed) == 2
    # a request that asks for less than the limit stays as it is
    body = chat("hi", num_predict=100)
    assert budget.limit_options(body, "/api/chat", 512, 4096) == []
    assert body["options"]["num_predict"] == 100


def test_management_endpoints_are_blocked(tmp_path):
    client, _, seen = make(tmp_path)
    assert client.request("DELETE", "/api/delete", json={"model": "x"}).status_code == 403
    assert client.post("/api/pull", json={"model": "x"}).status_code == 403
    assert seen == []


def test_forwards_and_gives_back_the_difference(tmp_path):
    client, app, seen = make(tmp_path)
    r = client.post("/api/chat", json=chat("hello there", num_predict=100))
    assert r.status_code == 200
    assert r.text.splitlines()[-1] == json.dumps({"done": True, "prompt_eval_count": 10, "eval_count": 20})
    assert seen[0][0] == "/api/chat"
    # the estimate was taken out first, then only the real cost stayed taken
    entry = read_log(tmp_path)[-1]
    assert entry["decision"] == "allow"
    assert entry["real_cost"] == budget.cost(10, 20)
    assert app.state.budgets.current("testclient") == 5000 - budget.cost(10, 20)


def test_missing_output_limit_is_set_before_forwarding(tmp_path):
    client, _, seen = make(tmp_path)
    client.post("/api/generate", json={"model": "m", "prompt": "count to 10000", "raw": True})
    assert seen[0][1]["options"]["num_predict"] == 512


def test_enforce_rejects_when_the_budget_is_used_up(tmp_path):
    client, app, seen = make(tmp_path, capacity=5000)
    # this user already used 4000 of 5000, and the request needs about 1000 + 2560
    app.state.budgets.take("testclient", 4000)
    r = client.post("/api/chat", json=chat("x" * 4000))
    assert r.status_code == 429
    # it would fit after waiting, so the gate says how long
    assert int(r.headers["Retry-After"]) > 0
    assert seen == []
    assert read_log(tmp_path)[-1]["decision"] == "reject"


def test_too_big_for_any_budget_has_no_retry_after(tmp_path):
    client, _, _ = make(tmp_path, capacity=1000)
    r = client.post("/api/chat", json=chat("x" * 40000))
    assert r.status_code == 429
    assert "Retry-After" not in r.headers


def test_shadow_mode_only_writes_it_down(tmp_path):
    client, _, seen = make(tmp_path, mode="shadow", capacity=1000)
    r = client.post("/api/chat", json=chat("x" * 40000))
    assert r.status_code == 200
    assert len(seen) == 1
    assert read_log(tmp_path)[-1]["decision"] == "would_reject"


def test_budget_fills_up_again():
    clock = FakeClock()
    b = budget.Budgets(capacity=600, per_minute=600, clock=clock)
    assert b.take("a", 600)[0]
    assert not b.take("a", 300)[0]
    clock.now += 30  # half a minute gives back half the budget
    assert b.take("a", 300)[0]
    # one user using it up doesn't touch anyone else
    assert b.take("b", 600)[0]


def test_queue_slot_is_free_again_after_each_answer(tmp_path):
    seen = []
    app = create_app(upstream="http://ollama", mode="shadow", capacity=5000, per_minute=5000,
                     max_output=512, max_ctx=4096, log_file=str(tmp_path / "gate.jsonl"),
                     transport=httpx.MockTransport(fake_ollama(seen)), queue="on")
    client = TestClient(app)
    for _ in range(3):
        assert client.post("/api/chat", json=chat("hi")).status_code == 200
    assert app.state.turns.free == 1
    assert "waited_ms" in read_log(tmp_path)[-1]
