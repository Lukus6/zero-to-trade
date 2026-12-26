"""Offline eval for learned buyer-score weights. Synthetic by design:
no real won/lost history exists yet (zero real users), so this checks
the mechanism, not real-world accuracy.

Two seeded populations of fictional buyers:

* price-and-type world: deals close on price band and buyer type,
  target market means nothing. The default weights (market 25) are
  wrong here; learned weights should beat them on held-out rows.
* default world: deals close in proportion to the default score
  itself. Learned weights should stay close and not lose much.

Train and test rows come from different seeds. Run:
    python eval/weights_eval.py
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradekit.buyers import DEFAULT_WEIGHTS, FEATURES, _auc, features, learn_weights

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SELLER = json.load(open(os.path.join(ROOT, "data/profile.example.json")))


def population(n, seed, world):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        row = {"name": f"B{i}", "country": rng.choice(["Kenya", "Peru"]),
               "categories": ["TBR"],
               "sizes": rng.choice([["315/80R22.5", "12R22.5"],
                                    ["12R22.5"], ["195/65R15"]]),
               "typical_order_containers": rng.choice([1, 3, 9]),
               "price_band": rng.choice(["budget", "mid", "premium"]),
               "type": rng.choice(["importer", "distributor", "fleet"])}
        if world == "price-type":
            p = 0.1 + {"budget": 0.55, "mid": 0.1, "premium": 0.0}[
                row["price_band"]] + (
                0.25 if row["type"] in ("importer", "distributor") else 0)
        else:
            feat, _ = features(SELLER, row)
            p = sum(DEFAULT_WEIGHTS[k] * feat[k] for k in FEATURES) / 130
        row["won"] = rng.random() < min(p, 0.95)
        rows.append(row)
    return rows


def held_out_auc(weights, rows):
    scores, labels = [], []
    for row in rows:
        feat, _ = features(SELLER, row)
        scores.append(sum(weights[k] * feat[k] for k in FEATURES))
        labels.append(1 if row["won"] else 0)
    return _auc(scores, labels)


def main():
    for world in ("price-type", "default"):
        train = population(300, seed=11, world=world)
        test = population(1000, seed=99, world=world)
        report = learn_weights(SELLER, train)
        print(f"{world} world (synthetic, train 300 / test 1000, "
              f"different seeds)")
        print(f"  held-out AUC default {held_out_auc(DEFAULT_WEIGHTS, test)}"
              f"  learned {held_out_auc(report['weights'], test)}")
        print("  learned weights: " + ", ".join(
            f"{k} {v:g}" for k, v in report["weights"].items()))
        print(f"  train CV AUC default {report['cv_auc_default']}"
              f"  learned {report['cv_auc_learned']}")


if __name__ == "__main__":
    main()
