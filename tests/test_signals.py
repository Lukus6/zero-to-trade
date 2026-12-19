import json
import os
import unittest
from datetime import date

from tradekit import signals

TODAY = date(2026, 12, 19)
SELLER = {"categories": ["TBR"], "target_markets": ["Nigeria"],
          "certificates": ["SONCAP"], "product": "truck tyres (TBR)"}


def buyer(**kw):
    b = {"name": "Example Co", "country": "Nigeria", "category": "TBR",
         "certificates_needed": [], "channel": "WhatsApp",
         "event": {"type": "new_branch", "date": "2026-12-10"},
         "decision_maker": {"name": "Adaeze O.",
                            "role": "Purchasing Manager", "verified": True}}
    b.update(kw)
    return b


class TestSignals(unittest.TestCase):
    def test_strong_signal_scores_high(self):
        r = signals.score_buyer(buyer(), SELLER, today=TODAY)
        self.assertGreaterEqual(r["score"], 90)

    def test_certificate_gate_excludes(self):
        r = signals.score_buyer(
            buyer(certificates_needed=["SASO"]), SELLER, today=TODAY)
        self.assertIsNone(r["score"])
        self.assertIn("SASO", r["excluded"])

    def test_stale_event_earns_nothing(self):
        r = signals.score_buyer(
            buyer(event={"type": "new_branch", "date": "2026-01-01"}),
            SELLER, today=TODAY)
        self.assertTrue(any("too old" in x for x in r["reasons"]))

    def test_no_decision_maker_scores_lower(self):
        with_person = signals.score_buyer(buyer(), SELLER, today=TODAY)
        without = signals.score_buyer(
            buyer(decision_maker={}), SELLER, today=TODAY)
        self.assertLess(without["score"], with_person["score"])

    def test_rank_orders_and_drops_excluded(self):
        rows = signals.rank(
            [buyer(name="Weak", decision_maker={}),
             buyer(name="Strong"),
             buyer(name="Gated", certificates_needed=["SASO"])],
            SELLER, today=TODAY)
        self.assertEqual([r["name"] for r in rows], ["Strong", "Weak"])

    def test_first_touch_references_event_no_price(self):
        row = signals.score_buyer(buyer(), SELLER, today=TODAY)
        draft = signals.first_touch(row, SELLER)
        self.assertIn("new branch", draft)
        self.assertIn("WhatsApp", draft)
        self.assertNotIn("$", draft)

    def test_example_data_is_fictional(self):
        path = os.path.join(os.path.dirname(__file__), "..",
                            "data", "signals.example.json")
        data = json.load(open(path, encoding="utf-8"))
        for b in data["buyers"]:
            self.assertTrue(b["contact"].endswith(".example"), b["name"])
        rows = signals.rank(data["buyers"], data["seller"], today=TODAY)
        self.assertGreaterEqual(rows[0]["score"], 90)


if __name__ == "__main__":
    unittest.main()
