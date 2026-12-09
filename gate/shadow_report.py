# Reads a shadow run of the gate and prints what I need to pick the budget:
#   - how good the cost guess was for each kind of request
#   - the most each source spent in any 60 s (the guessed cost, that's what the gate takes)
#   - what a few budget settings would have rejected if they had been on
#
#   python3 gate/shadow_report.py results/runs/gate-shadow [budget refill ...]
import heapq
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(__file__))
import budget

NAMES = {"172.28.0.20": "client", "172.28.0.30": "attacker"}


def kind(r, meta):
    who = NAMES.get(r["src"], r["src"])
    if who == "client":
        # the heavy user sends ~6000 characters, normal users far less
        return "client heavy" if r["est_in"] > 800 else "client normal"
    if who == "attacker":
        return "attacker resource" if r["ts"] < meta["flood_start"] else "attacker flood"
    return who


def busiest_minute(rows, key):
    rows = sorted(rows, key=lambda r: r["ts"])
    return max((sum(key(x) for x in rows if r["ts"] <= x["ts"] < r["ts"] + 60) for r in rows),
               default=0)


def replay(rows, capacity, per_minute):
    # takes the guess when a request starts and gives back the difference when it
    # ends, like the gate. A rejected request takes nothing.
    now = [0.0]
    b = budget.Budgets(capacity, per_minute, clock=lambda: now[0])
    ends, result = [], {}
    for r in sorted(rows, key=lambda r: r["ts"]):
        while ends and ends[0][0] <= r["ts"]:
            t, _, src, diff = heapq.heappop(ends)
            now[0] = t
            b.give_back(src, diff)
        now[0] = r["ts"]
        ok = b.take(r["src"], r["est_cost"])[0]
        who = NAMES.get(r["src"], r["src"])
        result.setdefault(who, [0, 0])[0 if ok else 1] += 1
        if ok and "real_cost" in r:
            heapq.heappush(ends, (r["ts"] + r["duration_ms"] / 1000, id(r), r["src"],
                                  r["est_cost"] - r["real_cost"]))
    return result


def main():
    run = sys.argv[1]
    with open(os.path.join(run, "meta.json")) as f:
        meta = json.load(f)
    with open(os.path.join(run, "gate", "decisions.jsonl")) as f:
        rows = [r for r in map(json.loads, filter(str.strip, f)) if "est_cost" in r]
    done = [r for r in rows if r.get("real_in")]

    print("guess vs real (1.00 = exact, above 1 = guessed too high)")
    for k in sorted({kind(r, meta) for r in done}):
        g = [r for r in done if kind(r, meta) == k]
        ins = [r["est_in"] / r["real_in"] for r in g]
        costs = [r["est_cost"] / r["real_cost"] for r in g]
        print(f"  {k:18} n={len(g):4}  input med {st.median(ins):.2f} (min {min(ins):.2f}, max {max(ins):.2f})"
              f"  cost med {st.median(costs):.2f} (min {min(costs):.2f})"
              f"  real cost med {st.median(r['real_cost'] for r in g):.0f}")

    print("most guessed cost in 60 s")
    for src in sorted({r["src"] for r in rows}):
        g = [r for r in rows if r["src"] == src]
        print(f"  {NAMES.get(src, src):9} {busiest_minute(g, lambda r: r['est_cost'])}")

    settings = [int(x) for x in sys.argv[2:]] or [12000, 12000]
    print("if it had been on (ok / rejected)")
    for capacity, per_minute in zip(settings[::2], settings[1::2]):
        res = replay(rows, capacity, per_minute)
        print(f"  budget {capacity}, refill {per_minute}/min: "
              + ", ".join(f"{who} {ok}/{rej}" for who, (ok, rej) in sorted(res.items())))


if __name__ == "__main__":
    main()
