"""Every file in data/ must still work with the command it feeds.

A broken example is the first thing a new user hits, and nothing else
in the suite reads these files, so they could rot unnoticed.
"""
import argparse
import json
import re
import unittest
from pathlib import Path

from tradekit import buyers, cli, inquiry, load, pi, query

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class ExampleDataTest(unittest.TestCase):
    def test_profile_and_buyers_rank(self):
        rows = buyers.rank(_load("profile.example.json"),
                           _load("buyers.example.json"))
        self.assertTrue(rows)
        self.assertIn("score", rows[0])

    def test_latam_profile_ranks_same_buyers(self):
        rows = buyers.rank(_load("profile_latam.example.json"),
                           _load("buyers.example.json"))
        self.assertTrue(rows)

    def test_inquiry_examples_all_score(self):
        lines = [json.loads(line) for line in
                 (DATA / "inquiries.example.jsonl").read_text(
                     encoding="utf-8").splitlines() if line.strip()]
        self.assertTrue(lines)
        for row in lines:
            r = inquiry.check(row["text"])
            self.assertGreaterEqual(r["score"], 0)
            self.assertLessEqual(r["score"], 100)

    def test_load_history_calibrates(self):
        r = load.plan("315/80R22.5", "40HQ", unit_kg=68,
                      history=_load("load_history.example.json"))
        self.assertTrue(r["calibrated"])
        self.assertGreater(r["pcs"], 0)

    def test_order_renders_pi_with_matching_total(self):
        order = _load("order.example.json")
        _, total, _ = pi.totals(order)
        self.assertGreater(total, 0)
        self.assertIn(f"{total:,.2f}", pi.render(order))

    def test_query_example_runs_all_reports(self):
        r = query.report(_load("query.example.json"), "all")
        self.assertEqual(sorted(r),
                         ["channel", "funnel", "monthly", "quality",
                          "tiers"])


class ReadmeCommandsTest(unittest.TestCase):
    def test_readme_documents_exactly_the_real_commands(self):
        parser = cli.build_parser()
        sub = next(a for a in parser._actions
                   if isinstance(a, argparse._SubParsersAction))
        real = set(sub.choices)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        documented = set(re.findall(r"python -m tradekit ([a-z]+)", readme))
        self.assertEqual(documented, real)


if __name__ == "__main__":
    unittest.main()
