# Summary of scripts/run-queue.sh: how long normal users waited during the attack,
# with the gate's line off and on. Writes results/queue.md and results/queue.json.
import glob
import json
import os
import sys

from analyze import analyze_run, pct, read_jsonl
from repeats import describe, permutation_p

CONDITIONS = ["baseline", "one-off", "one-on", "atonce-off", "atonce-on"]
METRICS = [
    ("user p50 s", lambda r: r["client_during"]["latency_p50_s"]),
    ("user p95 s", lambda r: r["client_during"]["latency_p95_s"]),
    ("user max s", lambda r: r["client_during"]["latency_max_s"]),
    ("user requests", lambda r: r["client_during"]["requests"]),
    ("user errors", lambda r: r["client_during"]["errors"]),
    ("attacker ok", lambda r: r["attacker"]["ok"]),
    ("attack lasted s", lambda r: round(r["window"][1] - r["window"][0], 1)),
]


def load(results):
    runs = []
    for meta in sorted(glob.glob(os.path.join(results, "queue", "seed*", "*", "*", "meta.json"))):
        d = os.path.dirname(meta)
        condition = os.path.basename(os.path.dirname(d))
        seed = os.path.basename(os.path.dirname(os.path.dirname(d)))
        r = analyze_run(d)
        attacker = read_jsonl(os.path.join(d, "attacker.jsonl"))
        r.update(seed=seed, condition=condition, attack_s=[e["latency_ms"] / 1000 for e in attacker])
        runs.append(r)
    return runs


def cell(s):
    return "-" if s is None else f"{s['mean']} ({s['min']}-{s['max']})"


def main(results="results"):
    runs = load(results)
    if not runs:
        print(f"no runs in {results}/queue, run ./scripts/run-queue.sh first")
        sys.exit(1)
    by = {c: [r for r in runs if r["condition"] == c] for c in CONDITIONS}
    table = {c: {name: describe([get(r) for r in rs]) for name, get in METRICS} for c, rs in by.items() if rs}

    out = [("The gate's line off and on. mean (min-max) over the runs, user numbers are for requests "
            "that started while the attack was running (baseline: the same part of the run)."), "",
           "| run | n | " + " | ".join(n for n, _ in METRICS) + " |", "|---" * (len(METRICS) + 2) + "|"]
    for c, stats in table.items():
        out.append(f"| {c} | {len(by[c])} | " + " | ".join(cell(stats[n]) for n, _ in METRICS) + " |")

    out += ["", "Line off vs on, exact permutation test on the runs' values:", "",
            "| attack | number | off | on | p |", "|---|---|---|---|---|"]
    for attack in ("one", "atonce"):
        for name, get in METRICS[:3]:
            a = [v for v in map(get, by[attack + "-off"]) if v is not None]
            b = [v for v in map(get, by[attack + "-on"]) if v is not None]
            if a and b:
                out.append(f"| {attack} | {name} | {cell(describe(a))} | {cell(describe(b))} "
                           f"| {permutation_p(a, b):.3f} |")

    # the attacker's side: the line makes its requests wait instead
    out += ["", "The attacker's own requests, all runs together:", "",
            "| run | requests | median s | slowest s |", "|---|---|---|---|"]
    for c, rs in by.items():
        times = [t for r in rs for t in r["attack_s"]]
        if times:
            out.append(f"| {c} | {len(times)} | {pct(times, 50):.1f} | {max(times):.1f} |")

    text = "\n".join(out) + "\n"
    with open(os.path.join(results, "queue.md"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(results, "queue.json"), "w", encoding="utf-8") as f:
        json.dump([{k: r[k] for k in ("seed", "condition", "client_during", "attacker", "attack_s")}
                   for r in runs], f, indent=2)
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
