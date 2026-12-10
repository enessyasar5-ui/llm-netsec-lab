# Summary of scripts/run-repeats.sh: the same runs as analyze.py, but every scenario
# was run with 5 seeds and with ollama doing 1, 2 or 4 requests at once.
# Instead of one number it shows the mean and how far the runs were apart (min-max),
# so I can see if a difference is real or just one lucky run.
#
# Reads results/repeats/p<parallel>-seed<seed>/<run>/ and writes:
#   results/repeats.md / repeats.json   mean (min-max) for every setting
#   results/repeats-runs.md / .csv      every single run, one line each
#   results/repeats-tests.md            are the differences bigger than chance?
#   results/repeats-*.png               the charts
# If results/runs/ (the first round, 7 Dec) is there, it's used for the speed check.
import csv
import glob
import itertools
import json
import os
import statistics
import sys

from analyze import COLORS, INK, INK2, LABELS, analyze_run, read_jsonl, style

# what I compare, as (name in the table, how to get it from one analyzed run)
METRICS = [
    ("user p50 s", lambda r: r["client_during"]["latency_p50_s"]),
    ("user p95 s", lambda r: r["client_during"]["latency_p95_s"]),
    ("user requests", lambda r: r["client_during"]["requests"]),
    ("attacker ok", lambda r: r["attacker"]["ok"]),
    ("attacker 429", lambda r: r["attacker"]["rate_limited"]),
    ("attacker tokens", lambda r: r["attacker"]["tokens"]),
    ("first alert s", lambda r: r["suricata"]["first_alert_after_s"]),
]
ORDER = {"baseline": 0, "flood": 1, "resource": 2}
NICE = {"baseline": "no attack", "flood": "flood", "resource": "resource"}


def describe(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {"n": len(values), "mean": round(statistics.mean(values), 2),
            "sd": round(statistics.stdev(values), 2) if len(values) > 1 else 0.0,
            "min": min(values), "max": max(values)}


def group(runs):
    # runs: list of (parallel, analyzed run) -> {(parallel, scenario, target): {metric: stats}}
    groups = {}
    for parallel, r in runs:
        groups.setdefault((parallel, r["scenario"], r["target"]), []).append(r)
    return {key: {name: describe([get(r) for r in rs]) for name, get in METRICS}
            for key, rs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][2], ORDER.get(kv[0][1], 9)))}


def permutation_p(a, b):
    """Two-sided exact permutation test on the difference of the means.
    With 5 against 5 there are only 252 ways to split the 10 values, so all of them
    are tried. The smallest p it can give is 2/252 = 0.008 (complete separation)."""
    a, b = list(a), list(b)
    both = a + b
    observed = abs(statistics.mean(a) - statistics.mean(b))
    hits = total = 0
    for idx in itertools.combinations(range(len(both)), len(a)):
        x = [both[i] for i in idx]
        y = [both[i] for i in range(len(both)) if i not in idx]
        total += 1
        if abs(statistics.mean(x) - statistics.mean(y)) >= observed - 1e-9:
            hits += 1
    return hits / total


def decode_speed(run_dir):
    # tokens per second of the attacker's long_output requests (prompt is 51 tokens,
    # answer 2000), so it's almost only writing speed: a check how fast the laptop was
    out = []
    for e in read_jsonl(os.path.join(run_dir, "attacker.jsonl")):
        if e.get("mode") == "long_output" and e.get("status") == 200 and e.get("eval_count"):
            out.append(e["eval_count"] / (e["latency_ms"] / 1000))
    return out


def cell(s):
    if s is None:
        return "-"
    if s["n"] == 1:
        return f"{s['mean']}"
    return f"{s['mean']} ({s['min']}-{s['max']})"


def load(results):
    runs, dirs = [], {}
    for d in sorted(glob.glob(os.path.join(results, "repeats", "p*-seed*", "*"))):
        if not os.path.exists(os.path.join(d, "meta.json")):
            continue
        folder = os.path.basename(os.path.dirname(d))
        parallel = int(folder.split("-")[0][1:])
        seed = int(folder.split("seed")[1])
        r = analyze_run(d)
        r["seed"] = seed
        runs.append((parallel, r))
        dirs[(parallel, seed, r["scenario"], r["target"])] = d
    return runs, dirs


def write_summary(table, results):
    lines = ["| parallel | run | n | " + " | ".join(name for name, _ in METRICS) + " |",
             "|---" * (len(METRICS) + 3) + "|"]
    for (parallel, scenario, target), stats in table.items():
        n = max((s["n"] for s in stats.values() if s), default=0)
        lines.append(f"| {parallel} | {scenario}-{target} | {n} | "
                     + " | ".join(cell(stats[name]) for name, _ in METRICS) + " |")
    text = "mean (min-max) over the seeds\n\n" + "\n".join(lines) + "\n"
    with open(os.path.join(results, "repeats.md"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(results, "repeats.json"), "w", encoding="utf-8") as f:
        json.dump([{"parallel": p, "scenario": s, "target": t, **stats}
                   for (p, s, t), stats in table.items()], f, indent=2)
    return text


def write_runs(runs, dirs, results):
    header = ["parallel", "seed", "scenario", "target", "user requests", "user errors",
              "user p50 s", "user p95 s", "user max s", "attacker requests", "attacker ok",
              "attacker 429", "attacker tokens", "alerts on attacker", "first alert s",
              "write speed tok/s"]
    rows = []
    for parallel, r in sorted(runs, key=lambda x: (x[0], x[1]["seed"], x[1]["target"], ORDER[x[1]["scenario"]])):
        speed = decode_speed(dirs[(parallel, r["seed"], r["scenario"], r["target"])])
        c, a, s = r["client_during"], r["attacker"], r["suricata"]
        rows.append([parallel, r["seed"], r["scenario"], r["target"], c["requests"], c["errors"],
                     c["latency_p50_s"], c["latency_p95_s"], c["latency_max_s"], a["requests"],
                     a["ok"], a["rate_limited"], a["tokens"], s["alerts_on_attacker"],
                     s["first_alert_after_s"],
                     round(statistics.mean(speed), 1) if speed else None])
    with open(os.path.join(results, "repeats-runs.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    with open(os.path.join(results, "repeats-runs.md"), "w", encoding="utf-8") as f:
        f.write("Every single run of the repeats (90 runs). The user numbers are for requests that "
                "started while the attack was running (for no attack: the same part of the run). "
                "\"write speed\" is the attacker's long_output requests, tokens per second.\n\n")
        f.write("| " + " | ".join(header) + " |\n" + "|---" * len(header) + "|\n")
        f.writelines("| " + " | ".join("-" if v is None else str(v) for v in row) + " |\n" for row in rows)


def write_tests(runs, results):
    def values(parallel, scenario, target, metric="user p50 s"):
        get = dict(METRICS)[metric]
        return [get(r) for p, r in runs if p == parallel and r["scenario"] == scenario and r["target"] == target]

    checks = [
        ("resource attack vs no attack (no limit, parallel 1)", values(1, "resource", "direct"), values(1, "baseline", "direct")),
        ("flood vs no attack (no limit, parallel 1)", values(1, "flood", "direct"), values(1, "baseline", "direct")),
        ("flood: no limit vs rate limit (parallel 1)", values(1, "flood", "direct"), values(1, "flood", "ratelimit")),
        ("resource: no limit vs rate limit (parallel 1)", values(1, "resource", "direct"), values(1, "resource", "ratelimit")),
        ("resource, no limit: parallel 1 vs parallel 4", values(1, "resource", "direct"), values(4, "resource", "direct")),
        ("flood, no limit: parallel 1 vs parallel 4", values(1, "flood", "direct"), values(4, "flood", "direct")),
        ("no attack: parallel 1 vs parallel 4", values(1, "baseline", "direct"), values(4, "baseline", "direct")),
    ]
    out = [("Is a difference bigger than what random runs give? Exact permutation test on the "
           "users' median (p50) of 5 runs against 5 runs. With 5 vs 5 the smallest possible p "
           "is 0.008, that means every run of one side was above every run of the other. "
           "p above 0.05 means I can't tell the two apart with this many runs.\n"),
           "| comparison | A mean (min-max) | B mean (min-max) | A / B | p |", "|---|---|---|---|---|"]
    for name, a, b in checks:
        da, db = describe(a), describe(b)
        out.append(f"| {name} | {cell(da)} | {cell(db)} | {da['mean'] / db['mean']:.2f} | {permutation_p(a, b):.3f} |")
    text = "\n".join(out) + "\n"
    with open(os.path.join(results, "repeats-tests.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return text


def charts(runs, dirs, results):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def dots(ax, x, ys, color, width=0.22):
        ys = [y for y in ys if y is not None]
        if not ys:
            return
        n = len(ys)
        xs = [x + (i - (n - 1) / 2) * (width / max(n - 1, 1)) for i in range(n)]
        mean = statistics.mean(ys)
        ax.bar(x, mean, width=width + 0.12, color=color, alpha=0.25, edgecolor="none")
        ax.vlines(x, min(ys), max(ys), color=color, linewidth=1.5)
        ax.scatter(xs, ys, s=22, color=color, edgecolors="white", linewidths=0.8, zorder=3)
        ax.text(x, max(ys), f"{mean:.1f}", ha="center", va="bottom", fontsize=8, color=INK)

    def pick(parallel, scenario, target, metric):
        get = dict(METRICS)[metric]
        return [get(r) for p, r in runs if p == parallel and r["scenario"] == scenario and r["target"] == target]

    # 1. the main result with every seed as a dot
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), dpi=150)
    fig.patch.set_facecolor("white")
    for ax, metric, title in ((axes[0], "user p50 s", "median (p50)"), (axes[1], "user p95 s", "slowest 5% (p95)")):
        style(ax)
        for j, s in enumerate(("baseline", "flood", "resource")):
            for i, t in enumerate(("direct", "ratelimit")):
                dots(ax, j + (i - 0.5) * 0.4, pick(1, s, t, metric), COLORS[t])
        ax.set_xticks(range(3))
        ax.set_xticklabels([NICE[s] if s == "baseline" else f"{s} attack" for s in ("baseline", "flood", "resource")], color=INK)
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.set_ylabel("seconds", color=INK2, fontsize=9)
    for t in ("direct", "ratelimit"):
        axes[0].scatter([], [], color=COLORS[t], label=LABELS[t])
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.suptitle("Normal users' wait during the attack, 5 runs each (dot = one run, bar = mean, line = min to max)",
                 fontsize=10.5, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(os.path.join(results, "repeats-latency.png"), facecolor="white")
    plt.close(fig)

    # 2. does it change if ollama works on more requests at once?
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), dpi=150)
    fig.patch.set_facecolor("white")
    panels = ((axes[0], "resource", "user p50 s", "users' median, resource attack"),
              (axes[1], "flood", "user p50 s", "users' median, flood"),
              (axes[2], "flood", "attacker ok", "flood requests that got an answer"))
    for ax, scenario, metric, title in panels:
        style(ax)
        for k, p in enumerate((1, 2, 4)):
            dots(ax, k, pick(p, scenario, "direct", metric), COLORS["direct"])
        ax.set_xticks(range(3))
        ax.set_xticklabels(["1 at a time", "2 at a time", "4 at a time"], color=INK, fontsize=8.5)
        ax.set_title(title, fontsize=10, color=INK, loc="left")
    axes[0].set_ylabel("seconds", color=INK2, fontsize=9)
    fig.suptitle("OLLAMA_NUM_PARALLEL 1, 2 and 4, no rate limit, 5 runs each",
                 fontsize=10.5, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(os.path.join(results, "repeats-parallel.png"), facecolor="white")
    plt.close(fig)

    # 3. when did suricata's first alert come, every run
    fig, ax = plt.subplots(figsize=(10, 3.8), dpi=150)
    fig.patch.set_facecolor("white")
    style(ax)
    groups = [("flood", "direct"), ("flood", "ratelimit"), ("resource", "direct"), ("resource", "ratelimit")]
    for j, (s, t) in enumerate(groups):
        ys = [v for p in (1, 2, 4) for v in pick(p, s, t, "first alert s") if v is not None]
        dots(ax, j, ys, COLORS[t], width=0.5)
    ax.set_yscale("log")
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([f"{s} attack\n{LABELS[t]}" for s, t in groups], color=INK, fontsize=8.5)
    ax.set_ylabel("seconds (log scale)", color=INK2, fontsize=9)
    fig.suptitle("Seconds from the attacker's first request to Suricata's first alert (15 runs each, all parallel settings)",
                 fontsize=10.5, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(os.path.join(results, "repeats-alert.png"), facecolor="white")
    plt.close(fig)

    # 4. how fast was the laptop: first round (battery) vs the repeats (plugged in)
    first = [v for t in ("direct", "ratelimit")
             for v in decode_speed(os.path.join(results, "runs", f"resource-{t}"))
             if os.path.exists(os.path.join(results, "runs", f"resource-{t}"))]
    night = [v for (p, s, sc, t), d in dirs.items() if sc == "resource" and p == 1 for v in decode_speed(d)]
    if first and night:
        fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
        fig.patch.set_facecolor("white")
        style(ax)
        dots(ax, 0, first, INK2, width=0.3)
        dots(ax, 1, night, COLORS["direct"], width=0.5)
        ax.set_xticks([0, 1])
        ax.set_xticklabels([f"7 Dec, on battery\n({len(first)} requests)", f"10 Dec, plugged in\n({len(night)} requests)"],
                           color=INK, fontsize=9)
        ax.set_ylabel("tokens per second", color=INK2, fontsize=9)
        fig.suptitle("Same request (write 2000 tokens), same model: how fast the laptop wrote",
                     fontsize=10.5, color=INK, x=0.01, ha="left")
        fig.tight_layout()
        fig.savefig(os.path.join(results, "repeats-speed.png"), facecolor="white")
        plt.close(fig)
    return first, night


def main(results="results"):
    runs, dirs = load(results)
    if not runs:
        print(f"no runs in {results}/repeats, run ./scripts/run-repeats.sh first")
        sys.exit(1)
    print(write_summary(group(runs), results))
    write_runs(runs, dirs, results)
    print(write_tests(runs, results))
    first, night = charts(runs, dirs, results)
    if first and night:
        print(f"write speed tok/s: 7 Dec {describe(first)}, 10 Dec {describe(night)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
