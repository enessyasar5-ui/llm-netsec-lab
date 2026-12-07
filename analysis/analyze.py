# Reads every run in results/runs/ and writes:
#   results/summary.json   all the numbers
#   results/summary.md     the same numbers as a table
#   results/latency.png, results/timeline-resource.png
#
# What I want to know for each run:
#   - how long normal users waited while the attack was going on
#   - how much the attacker got through (requests, tokens) and how much was blocked
#   - what suricata said: alerts on the attacker, alerts on normal users (false
#     alarms) and how long until the first alert
import glob
import json
import math
import os
import sys
from datetime import datetime

# fixed in docker-compose.yml
IPS = {"172.28.0.10": "ollama", "172.28.0.11": "ratelimit",
       "172.28.0.20": "client", "172.28.0.30": "attacker"}
CLIENT_IP = "172.28.0.20"
ATTACKER_IP = "172.28.0.30"
RATELIMIT_IP = "172.28.0.11"
OLLAMA_IP = "172.28.0.10"


def is_forwarded_copy(alert):
    """True for the nginx -> ollama copy of a request suricata already saw."""
    return alert["src"] == RATELIMIT_IP and alert["dst"] == OLLAMA_IP

# requests that actually make the model work (tags/show/embed are cheap)
MODEL_ENDPOINTS = {"/api/chat", "/api/generate"}


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def pct(values, p):
    """p-th percentile, nearest rank. None if there's nothing to measure."""
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    # nearest rank: the smallest value that has at least p% of the values at or below it
    k = max(0, min(len(values) - 1, math.ceil(p / 100 * len(values)) - 1))
    return values[k]


def eve_time(ts):
    # suricata writes e.g. 2026-12-07T01:00:54.123456+0000
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%f%z").timestamp()


def load_alerts(path):
    alerts = []
    for e in read_jsonl(path):
        if e.get("event_type") != "alert":
            continue
        alerts.append({"ts": eve_time(e["timestamp"]),
                       "sig": e["alert"]["signature"],
                       "sid": e["alert"]["signature_id"],
                       "src": e.get("src_ip"), "dst": e.get("dest_ip")})
    return alerts


def involves(alert, ip):
    return alert["src"] == ip or alert["dst"] == ip


def client_stats(entries):
    model = [e for e in entries if e.get("endpoint") in MODEL_ENDPOINTS]
    ok = [e for e in model if e.get("status") == "ok"]
    return {
        "requests": len(model),
        "errors": len(model) - len(ok),
        "rate_limited": sum(1 for e in model if e.get("http_status") == 429),
        "latency_p50_s": sec(pct([e["latency_ms"] for e in ok], 50)),
        "latency_p95_s": sec(pct([e["latency_ms"] for e in ok], 95)),
        "latency_max_s": sec(max((e["latency_ms"] for e in ok), default=None)),
        "ttft_p50_s": sec(pct([e.get("ttft_ms") for e in ok], 50)),
        "ttft_p95_s": sec(pct([e.get("ttft_ms") for e in ok], 95)),
    }


def sec(ms):
    return None if ms is None else round(ms / 1000, 2)


def analyze_run(d):
    with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    client = read_jsonl(os.path.join(d, "client.jsonl"))
    attacker = read_jsonl(os.path.join(d, "attacker.jsonl"))
    alerts = load_alerts(os.path.join(d, "suricata", "eve.json"))

    # the window I compare: while the attack runs. The baseline has no attack,
    # so there it's the same part of the run (after ATTACK_DELAY) with no attack.
    w_start = meta["attack_start"]
    w_end = meta["attack_end"] if meta["scenario"] != "baseline" else meta["end"]
    before = [e for e in client if e["ts_start"] < w_start]
    during = [e for e in client if w_start <= e["ts_start"] <= w_end]

    # nginx forwards every request to ollama, so suricata sees it twice: once
    # from the real sender and once from nginx. Count only the first one.
    # (only nginx -> ollama is a copy; e.g. a port scan alert on nginx itself also
    # has nginx as the source, and that one is real)
    unique = [a for a in alerts if not is_forwarded_copy(a)]
    on_attacker = [a for a in unique if involves(a, ATTACKER_IP)]
    false_alarms = [a for a in unique if involves(a, CLIENT_IP)]

    first_attack = min((e["ts_start"] for e in attacker), default=None)
    first_alert = min((a["ts"] for a in on_attacker), default=None)
    mttd = None
    if first_attack is not None and first_alert is not None:
        mttd = round(first_alert - first_attack, 2)

    att_ok = [e for e in attacker if e.get("status") == 200]
    sigs = {}
    for a in on_attacker:
        sigs[a["sig"]] = sigs.get(a["sig"], 0) + 1

    return {
        "name": meta["name"], "scenario": meta["scenario"], "target": meta["target"],
        "client_before": client_stats(before),
        "client_during": client_stats(during),
        "attacker": {
            "requests": len(attacker),
            "ok": len(att_ok),
            "rate_limited": sum(1 for e in attacker if e.get("status") == 429),
            "other_errors": sum(1 for e in attacker if e.get("status") not in (200, 429)),
            "tokens": sum((e.get("prompt_eval_count") or 0) + (e.get("eval_count") or 0)
                          for e in att_ok),
        },
        "suricata": {
            "alerts_raw": len(alerts),
            "alerts_on_attacker": len(on_attacker),
            "false_alarms_on_users": len(false_alarms),
            "first_alert_after_s": mttd,
            "by_signature": sigs,
        },
        # for the timeline chart
        "points": [{"t": e["ts_start"] - meta["start"], "lat": e["latency_ms"] / 1000,
                    "ok": e.get("status") == "ok"}
                   for e in client if e.get("endpoint") in MODEL_ENDPOINTS],
        "window": [w_start - meta["start"], w_end - meta["start"]],
    }


def fmt(v, unit=""):
    return "-" if v is None else f"{v}{unit}"


def write_table(runs, path):
    lines = [
        "| run | user p50 | user p95 | user TTFT p95 | user errors | attacker ok / 429 | attacker tokens | alerts on attacker | false alarms | first alert |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        c, a, s = r["client_during"], r["attacker"], r["suricata"]
        lines.append(
            f"| {r['name']} | {fmt(c['latency_p50_s'], ' s')} | {fmt(c['latency_p95_s'], ' s')} "
            f"| {fmt(c['ttft_p95_s'], ' s')} | {c['errors']}/{c['requests']} "
            f"| {a['ok']} / {a['rate_limited']} | {a['tokens']} | {s['alerts_on_attacker']} "
            f"| {s['false_alarms_on_users']} | {fmt(s['first_alert_after_s'], ' s')} |")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# colors from a colorblind-checked palette: blue = no rate limit, orange = rate limit
COLORS = {"direct": "#257de0", "ratelimit": "#f47230"}
LABELS = {"direct": "no rate limit", "ratelimit": "nginx rate limit"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def style(ax):
    ax.set_facecolor("white")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_latency(runs, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    scenarios = [s for s in ("baseline", "flood", "resource")
                 if any(r["scenario"] == s for r in runs)]
    targets = [t for t in ("direct", "ratelimit") if any(r["target"] == t for r in runs)]
    by = {(r["scenario"], r["target"]): r for r in runs}

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), dpi=150)
    fig.patch.set_facecolor("white")
    width = 0.36
    for ax, key, title in ((axes[0], "latency_p50_s", "median (p50)"),
                           (axes[1], "latency_p95_s", "slowest 5% (p95)")):
        style(ax)
        for i, t in enumerate(targets):
            xs, ys = [], []
            for j, s in enumerate(scenarios):
                r = by.get((s, t))
                v = r["client_during"][key] if r else None
                xs.append(j + (i - (len(targets) - 1) / 2) * (width + 0.02))
                ys.append(v or 0)
            bars = ax.bar(xs, ys, width=width, color=COLORS[t], label=LABELS[t],
                          edgecolor="white", linewidth=1)
            for b, v in zip(bars, ys):
                ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f}",
                        ha="center", va="bottom", fontsize=8, color=INK)
        ax.set_xticks(range(len(scenarios)))
        ax.set_xticklabels(["no attack" if s == "baseline" else f"{s} attack" for s in scenarios],
                           color=INK)
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.set_ylabel("seconds", color=INK2, fontsize=9)
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.suptitle("How long a normal user's chat/generate request took during the attack",
                 fontsize=11, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def chart_timeline(runs, scenario, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sel = [r for r in runs if r["scenario"] == scenario]
    if not sel:
        return
    sel.sort(key=lambda r: r["target"])
    fig, axes = plt.subplots(len(sel), 1, figsize=(10, 2.6 * len(sel)), dpi=150,
                             sharex=True, sharey=True, squeeze=False)
    fig.patch.set_facecolor("white")
    for ax, r in zip(axes[:, 0], sel):
        style(ax)
        ax.axvspan(r["window"][0], r["window"][1], color="#f0f0f0", zorder=0)
        ax.text(r["window"][0] + 4, 0.04, f"{scenario} attack running", transform=ax.get_xaxis_transform(),
                fontsize=8, color=INK2, va="bottom")
        ok = [p for p in r["points"] if p["ok"]]
        bad = [p for p in r["points"] if not p["ok"]]
        ax.scatter([p["t"] for p in ok], [p["lat"] for p in ok], s=22, color=COLORS[r["target"]],
                   edgecolors="white", linewidths=1, zorder=3)
        if bad:
            ax.scatter([p["t"] for p in bad], [p["lat"] for p in bad], s=28, marker="x",
                       color=INK, zorder=3, label="failed")
            ax.legend(frameon=False, fontsize=8, loc="upper right")
        ax.set_title(LABELS[r["target"]], fontsize=10, color=INK, loc="left")
        ax.set_ylabel("seconds", color=INK2, fontsize=9)
    axes[-1, 0].set_xlabel("seconds since the run started", color=INK2, fontsize=9)
    fig.suptitle("Every chat/generate request of the normal users (one dot each)",
                 fontsize=11, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def main(results="results"):
    dirs = sorted(d for d in glob.glob(os.path.join(results, "runs", "*"))
                  if os.path.exists(os.path.join(d, "meta.json")))
    if not dirs:
        print(f"no runs in {results}/runs, run ./scripts/run-experiments.sh first")
        sys.exit(1)
    order = {"baseline": 0, "flood": 1, "resource": 2}
    runs = sorted((analyze_run(d) for d in dirs),
                  key=lambda r: (r["target"], order.get(r["scenario"], 9)))
    slim = [{k: v for k, v in r.items() if k not in ("points", "window")} for r in runs]
    with open(os.path.join(results, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(slim, f, indent=2)
    write_table(runs, os.path.join(results, "summary.md"))
    chart_latency(runs, os.path.join(results, "latency.png"))
    chart_timeline(runs, "resource", os.path.join(results, "timeline-resource.png"))
    chart_timeline(runs, "flood", os.path.join(results, "timeline-flood.png"))
    with open(os.path.join(results, "summary.md"), encoding="utf-8") as f:
        print(f.read())
    for r in slim:
        print(r["name"], json.dumps(r["suricata"]["by_signature"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
