# Tests for analysis/analyze.py with small fake logs, so they run without
# docker, ollama or a model.
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "analysis"))

import analyze


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)


def test_pct_nearest_rank():
    assert analyze.pct([], 50) is None
    assert analyze.pct([5], 95) == 5
    assert analyze.pct([1, 2, 3, 4], 50) == 2
    assert analyze.pct(list(range(1, 101)), 95) == 95
    # None values (e.g. no TTFT for a non-streaming request) are skipped
    assert analyze.pct([None, 3, None, 1], 50) == 1


def test_eve_time():
    assert analyze.eve_time("1970-01-01T00:00:10.500000+0000") == 10.5


def make_run(tmp_path, scenario="resource", target="ratelimit"):
    d = tmp_path / "runs" / f"{scenario}-{target}"
    meta = {"name": f"{scenario}-{target}", "scenario": scenario, "target": target,
            "start": 1000.0, "attack_start": 1060.0, "attack_end": 1200.0, "end": 1300.0}
    os.makedirs(d / "suricata")
    (d / "meta.json").write_text(json.dumps(meta))
    write_jsonl(str(d / "client.jsonl"), [
        # before the attack
        {"ts_start": 1010, "endpoint": "/api/chat", "status": "ok", "latency_ms": 1000, "ttft_ms": 200},
        # during the attack
        {"ts_start": 1100, "endpoint": "/api/chat", "status": "ok", "latency_ms": 30000, "ttft_ms": 29000},
        {"ts_start": 1110, "endpoint": "/api/generate", "status": "ok", "latency_ms": 20000},
        {"ts_start": 1120, "endpoint": "/api/generate", "status": "error: ResponseError: x",
         "latency_ms": 5, "http_status": 429},
        # cheap requests don't count as model requests
        {"ts_start": 1130, "endpoint": "/api/tags", "status": "ok", "latency_ms": 3},
    ])
    write_jsonl(str(d / "attacker.jsonl"), [
        {"ts_start": 1061, "status": 200, "prompt_eval_count": 5000, "eval_count": 400},
        {"ts_start": 1062, "status": 429},
    ])
    write_jsonl(str(d / "suricata" / "eve.json"), [
        {"event_type": "flow"},
        # the attacker's request, seen on the way to nginx...
        {"event_type": "alert", "timestamp": "1970-01-01T00:17:44.000000+0000",
         "src_ip": "172.28.0.30", "dest_ip": "172.28.0.11",
         "alert": {"signature": "LAB cost: big body", "signature_id": 1000030}},
        # ...and again from nginx to ollama: must not be counted twice
        {"event_type": "alert", "timestamp": "1970-01-01T00:17:44.100000+0000",
         "src_ip": "172.28.0.11", "dest_ip": "172.28.0.10",
         "alert": {"signature": "LAB cost: big body", "signature_id": 1000030}},
        # an alert on a normal user = false alarm
        {"event_type": "alert", "timestamp": "1970-01-01T00:18:00.000000+0000",
         "src_ip": "172.28.0.20", "dest_ip": "172.28.0.11",
         "alert": {"signature": "LAB flood", "signature_id": 1000020}},
    ])
    return d


def test_analyze_run(tmp_path):
    r = analyze.analyze_run(str(make_run(tmp_path)))

    before, during = r["client_before"], r["client_during"]
    assert before["requests"] == 1 and before["latency_p50_s"] == 1.0
    assert during["requests"] == 3          # tags not counted
    assert during["errors"] == 1 and during["rate_limited"] == 1
    assert during["latency_p95_s"] == 30.0
    assert during["ttft_p95_s"] == 29.0

    assert r["attacker"] == {"requests": 2, "ok": 1, "rate_limited": 1,
                             "other_errors": 0, "tokens": 5400}

    s = r["suricata"]
    assert s["alerts_raw"] == 3
    assert s["alerts_on_attacker"] == 1      # nginx's copy dropped
    assert s["false_alarms_on_users"] == 1
    assert s["first_alert_after_s"] == 3.0   # alert at 1064, first attack request at 1061


def test_only_nginx_to_ollama_is_a_copy():
    # nginx forwarding to ollama: a copy of a request already seen
    assert analyze.is_forwarded_copy({"src": "172.28.0.11", "dst": "172.28.0.10"})
    # a port scan of nginx: the reset comes from nginx, but the alert is real
    assert not analyze.is_forwarded_copy({"src": "172.28.0.11", "dst": "172.28.0.30"})
    assert not analyze.is_forwarded_copy({"src": "172.28.0.30", "dst": "172.28.0.11"})


def test_baseline_window_is_rest_of_run(tmp_path):
    d = make_run(tmp_path, scenario="baseline")
    r = analyze.analyze_run(str(d))
    assert r["window"] == [60.0, 300.0]


def test_main_writes_outputs(tmp_path):
    make_run(tmp_path, scenario="baseline", target="direct")
    make_run(tmp_path, scenario="resource", target="direct")
    analyze.main(str(tmp_path))
    for name in ("summary.json", "summary.md", "latency.png", "timeline-resource.png"):
        assert (tmp_path / name).exists(), name


def test_repeats_mean_and_spread():
    import repeats

    def run(p50, tokens):
        return {"scenario": "resource", "target": "direct",
                "client_during": {"latency_p50_s": p50, "latency_p95_s": None, "requests": 4},
                "attacker": {"ok": 4, "rate_limited": 0, "tokens": tokens},
                "suricata": {"first_alert_after_s": None}}

    table = repeats.group([(1, run(100, 16000)), (1, run(120, 15000)), (4, run(50, 16000))])
    one = table[(1, "resource", "direct")]
    assert one["user p50 s"] == {"n": 2, "mean": 110, "sd": 14.14, "min": 100, "max": 120}
    # a value that's missing in every run (no alert) stays empty instead of 0
    assert one["first alert s"] is None
    assert table[(4, "resource", "direct")]["user p50 s"]["n"] == 1
