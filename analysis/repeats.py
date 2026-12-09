# Summary of scripts/run-repeats.sh: the same runs as analyze.py, but every scenario
# was run with several seeds and with ollama doing 1, 2 or 4 requests at once.
# Instead of one number it shows the mean and how far the runs were apart (min-max),
# so I can see if a difference is real or just one lucky run.
#
# Reads results/repeats/p<parallel>-seed<seed>/<run>/, writes results/repeats.md and
# results/repeats.json.
import glob
import json
import os
import statistics
import sys

from analyze import analyze_run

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
            for key, rs in sorted(groups.items())}


def cell(s):
    if s is None:
        return "-"
    if s["n"] == 1:
        return f"{s['mean']}"
    return f"{s['mean']} ({s['min']}-{s['max']})"


def main(results="results"):
    runs = []
    for d in sorted(glob.glob(os.path.join(results, "repeats", "p*-seed*", "*"))):
        if not os.path.exists(os.path.join(d, "meta.json")):
            continue
        parallel = int(os.path.basename(os.path.dirname(d)).split("-")[0][1:])
        runs.append((parallel, analyze_run(d)))
    if not runs:
        print(f"no runs in {results}/repeats, run ./scripts/run-repeats.sh first")
        sys.exit(1)
    table = group(runs)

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
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
