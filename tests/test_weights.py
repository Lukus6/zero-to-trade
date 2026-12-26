import json
import os
import random
import unittest

from tradekit.buyers import (DEFAULT_WEIGHTS, check_weights, features,
                             learn_weights, rank, rule_score)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SELLER = json.load(open(os.path.join(ROOT, "data/profile.example.json")))


def history(n=120, seed=7):
    """Synthetic history where price band and buyer type decide the
    deal and target market does not, so learned weights should move
    toward price/type and away from market."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        row = {"name": f"H{i}", "country": rng.choice(["Kenya", "Peru"]),
               "categories": ["TBR"],
               "sizes": rng.choice([["315/80R22.5", "12R22.5"],
                                    ["195/65R15"]]),
               "typical_order_containers": rng.choice([1, 3, 9]),
               "price_band": rng.choice(["budget", "mid", "premium"]),
               "type": rng.choice(["importer", "fleet"])}
        p = 0.15 + {"budget": 0.55, "mid": 0.1, "premium": 0.0}[
            row["price_band"]] + (0.25 if row["type"] == "importer" else 0)
        row["won"] = rng.random() < p
        rows.append(row)
    return rows


class WeightsTest(unittest.TestCase):
    def test_default_score_unchanged(self):
        buyer = {"name": "A", "country": "Kenya", "categories": ["TBR"],
                 "sizes": ["12R22.5"], "typical_order_containers": 2,
                 "price_band": "mid", "type": "importer"}
        score, _ = rule_score(SELLER, buyer)
        # market 25 + sizes 30 + moq 10 + capacity 10 + price gap1 7
        # + type 10
        self.assertEqual(score, 92.0)

    def test_check_weights_normalises_and_caps(self):
        w = check_weights({"market": 1000, "price": 1000})
        self.assertEqual(w["market"], 50.0)
        self.assertAlmostEqual(sum(w.values()), 100.0, places=1)

    def test_check_weights_rejects_bad_input(self):
        for bad in ({"markets": 10}, {"market": -1}, {"market": "high"},
                    {"market": 0}, {}, "market"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                check_weights(bad)

    def test_learned_weights_follow_history(self):
        report = learn_weights(SELLER, history())
        self.assertIsNone(report["fallback"])
        w = report["weights"]
        self.assertGreater(w["price"], DEFAULT_WEIGHTS["price"])
        self.assertGreater(w["type"], DEFAULT_WEIGHTS["type"])
        self.assertLess(w["market"], DEFAULT_WEIGHTS["market"])
        self.assertTrue(all(0 <= v <= 50 for v in w.values()))
        self.assertAlmostEqual(sum(w.values()), 100.0, places=1)

    def test_learned_beats_default_out_of_fold(self):
        report = learn_weights(SELLER, history())
        self.assertGreater(report["cv_auc_learned"],
                           report["cv_auc_default"])

    def test_small_history_keeps_defaults(self):
        report = learn_weights(SELLER, history(10))
        self.assertIsNotNone(report["fallback"])
        self.assertEqual(report["weights"], DEFAULT_WEIGHTS)
        self.assertIsNone(report["cv_auc_learned"])

    def test_one_sided_history_keeps_defaults(self):
        rows = history(40)
        for row in rows:
            row["won"] = True
        report = learn_weights(SELLER, rows)
        self.assertIsNotNone(report["fallback"])
        self.assertEqual(report["weights"], DEFAULT_WEIGHTS)

    def test_gated_rows_do_not_train(self):
        rows = history()
        gated = [dict(r, name=f"G{i}", categories=["PCR"])
                 for i, r in enumerate(history(30, seed=3))]
        report = learn_weights(SELLER, rows + gated)
        self.assertEqual(report["gated_out"], 30)
        self.assertEqual(report["n"], 120)

    def test_missing_won_is_an_error(self):
        rows = history(30)
        del rows[0]["won"]
        with self.assertRaises(ValueError):
            learn_weights(SELLER, rows)

    def test_hard_gate_survives_any_weights(self):
        buyer = {"name": "A", "country": "Kenya", "categories": ["TBR"],
                 "certs_required": ["SASO"]}
        score, why = rule_score(SELLER, buyer,
                                weights={"market": 50, "price": 50})
        self.assertIsNone(score)
        self.assertEqual(why, ["needs SASO"])
        feat, _ = features(SELLER, buyer)
        self.assertIsNone(feat)

    def test_weights_change_ranking(self):
        pool = [
            {"name": "InMarket", "country": "Kenya",
             "categories": ["TBR"], "sizes": ["195/65R15"],
             "typical_order_containers": 1, "price_band": "premium",
             "type": "fleet", "description": ""},
            {"name": "RightPrice", "country": "Peru",
             "categories": ["TBR"], "sizes": ["195/65R15"],
             "typical_order_containers": 1, "price_band": "budget",
             "type": "fleet", "description": ""},
        ]
        self.assertEqual(rank(SELLER, pool, top=1)[0]["name"], "InMarket")
        learned = learn_weights(SELLER, history())["weights"]
        self.assertEqual(rank(SELLER, pool, top=1,
                              weights=learned)[0]["name"], "RightPrice")


if __name__ == "__main__":
    unittest.main()
