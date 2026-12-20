#!/usr/bin/env python3
"""Signal-engine evaluation: invariants, sensitivity, throughput.

There is no labelled ground truth for "which buyer would have replied"
yet (zero real users so far), so this does not invent an accuracy
number. Instead it measures what can be measured honestly:

1. Invariants -- determinism, monotone freshness decay, the
   certificate gate cannot be outscored, scores stay in 0-100.
2. Decay table -- what each event type is worth at 0/30/60/90 days.
3. Ablation -- on a seeded synthetic population, how much ranking
   quality (against the full engine's own top-20) each component
   carries. Synthetic and self-referential: it shows which rules do
   the work, not that the rules are right.
4. Sensitivity -- Spearman rank correlation of the ranking when every
   event weight is perturbed by +/-20% (seeded), i.e. how much the
   answer depends on hand-picked weights.
5. Throughput -- buyers scored per second, pure stdlib.

Run:  python eval/signal_eval.py          (report)
      python eval/signal_eval.py --check  (invariants only, exit 1 on fail)
"""
import argparse
import random
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tradekit import signals  # noqa: E402

TODAY = date(2026, 12, 20)
SELLER = {"categories": ["TBR"], "target_markets": ["Nigeria", "Kenya"],
          "certificates": ["SONCAP", "GCC"], "product": "truck tyres (TBR)"}
ROLES = ["Owner", "Purchasing Manager", "Director", "Import Manager",
         "Sales Rep", ""]


def synthetic_population(n=2000, seed=20261220):
    """Seeded fictional buyers. Not real companies, not real outcomes."""
    rng = random.Random(seed)
    buyers = []
    for i in range(n):
        buyers.append({
            "name": f"Synthetic Buyer {i}",
            "country": rng.choice(["Nigeria", "Kenya", "Ghana", "Morocco"]),
            "category": rng.choice(["TBR", "TBR", "PCR"]),
            "certificates_needed": rng.choice([[], [], ["SONCAP"], ["SASO"]]),
            "event": {"type": rng.choice(list(signals.EVENT_WEIGHT)),
                      "date": (TODAY - timedelta(
                          days=rng.randint(0, 150))).isoformat()},
            "decision_maker": {
                "name": rng.choice(["A. Example", "B. Example", ""]),
                "role": rng.choice(ROLES),
                "verified": rng.random() < 0.5},
        })
    return buyers


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) *
           sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else 1.0


def check_invariants(buyers):
    failures = []
    first = [signals.score_buyer(b, SELLER, today=TODAY)["score"]
             for b in buyers[:200]]
    again = [signals.score_buyer(b, SELLER, today=TODAY)["score"]
             for b in buyers[:200]]
    if first != again:
        failures.append("not deterministic")
    for event in signals.EVENT_WEIGHT:
        scores = []
        for age in range(0, 200, 5):
            b = {"name": "X", "country": "Nigeria", "category": "TBR",
                 "certificates_needed": [],
                 "event": {"type": event,
                           "date": (TODAY - timedelta(days=age)).isoformat()},
                 "decision_maker": {"name": "A", "role": "Owner",
                                    "verified": True}}
            scores.append(signals.score_buyer(b, SELLER, today=TODAY)["score"])
        if scores != sorted(scores, reverse=True):
            failures.append(f"decay not monotone: {event}")
    for b in buyers:
        r = signals.score_buyer(b, SELLER, today=TODAY)
        if r["score"] is not None and not 0 <= r["score"] <= 100:
            failures.append("score out of bounds")
            break
        needed = {c.upper() for c in b["certificates_needed"]}
        if needed - set(SELLER["certificates"]) and r["score"] is not None:
            failures.append("certificate gate leaked")
            break
    return failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="invariants only; exit 1 on failure")
    args = ap.parse_args()
    buyers = synthetic_population()
    failures = check_invariants(buyers)
    if args.check:
        if failures:
            print("FAIL:", "; ".join(failures))
            return 1
        print("signal invariants ok: deterministic, monotone decay, "
              "certificate gate, 0-100 bounds")
        return 0

    print("Signal engine evaluation (synthetic population, seeded; "
          "no real-user accuracy claim)")
    print(f"invariants: {'ok' if not failures else failures}")
    print("\ndecay: event points by age in days")
    print(f"{'event':<22}{'0d':>5}{'30d':>5}{'60d':>5}{'90d':>5}{'91d':>5}")
    for event, w in signals.EVENT_WEIGHT.items():
        row = []
        for age in (0, 30, 60, 90, 91):
            pts = round(w * (1 - age / 180)) if age <= 90 else 0
            row.append(pts)
        print(f"{event:<22}" + "".join(f"{p:>5}" for p in row))

    scored = [(b, signals.score_buyer(b, SELLER, today=TODAY))
              for b in buyers]
    live = [(b, r) for b, r in scored if r["score"] is not None]
    gated = len(scored) - len(live)
    top20 = {id(b) for b, _ in sorted(live, key=lambda x: -x[1]["score"])[:20]}
    print(f"\npopulation {len(buyers)} synthetic buyers, "
          f"{gated} certificate-gated, {len(live)} scored")

    def ablated_top20(mutate):
        rows = []
        for b, _ in live:
            b2 = mutate({**b, "event": dict(b["event"]),
                         "decision_maker": dict(b["decision_maker"])})
            rows.append((b, signals.score_buyer(b2, SELLER,
                                                today=TODAY)["score"]))
        return {id(b) for b, _ in sorted(rows, key=lambda x: -x[1])[:20]}

    ablations = {
        "no event": lambda b: (b.update(event={}), b)[1],
        "no decision maker": lambda b: (b.update(decision_maker={}), b)[1],
        "identity unverified": lambda b: (
            b["decision_maker"].update(verified=False), b)[1],
        "category always fits": lambda b: (b.update(category="TBR"), b)[1],
        "market always fits": lambda b: (b.update(country="Nigeria"), b)[1],
    }
    print("\nablation: overlap with full-engine top-20 (of 20)")
    for name, mutate in ablations.items():
        print(f"  {name:<24}{len(top20 & ablated_top20(mutate)):>3}/20")

    base = [r["score"] for _, r in live]
    rng = random.Random(7)
    corrs = []
    original = dict(signals.EVENT_WEIGHT)
    try:
        for _ in range(30):
            signals.EVENT_WEIGHT = {
                k: v * rng.uniform(0.8, 1.2) for k, v in original.items()}
            perturbed = [signals.score_buyer(b, SELLER, today=TODAY)["score"]
                         for b, _ in live]
            corrs.append(spearman(base, perturbed))
    finally:
        signals.EVENT_WEIGHT = original
    print(f"\nsensitivity: event weights +/-20%, 30 seeded runs, "
          f"Spearman rho min {min(corrs):.3f} mean {sum(corrs)/len(corrs):.3f}")

    reps = 5
    t0 = time.perf_counter()
    for _ in range(reps):
        for b in buyers:
            signals.score_buyer(b, SELLER, today=TODAY)
    dt = time.perf_counter() - t0
    print(f"throughput: {reps * len(buyers) / dt:,.0f} buyers/sec "
          f"(stdlib only, this machine)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
