import csv
import io
import json
import os
import unittest

from tradekit import query

DATA = json.load(open(os.path.join(
    os.path.dirname(__file__), "..", "data", "query.example.json")))


class TestQuery(unittest.TestCase):
    def setUp(self):
        self.con = query.connect(DATA)

    def tearDown(self):
        self.con.close()

    def test_funnel_counts_and_pct(self):
        rows = {r["stage"]: r for r in query.funnel(self.con)}
        self.assertEqual(rows["won"]["n"], 3)
        self.assertEqual(rows["quoted"]["n"], 3)
        self.assertEqual(rows["inquiry"]["pct_of_total"], 20.0)

    def test_channel_join_aggregate_and_rank(self):
        rows = query.channel(self.con)
        by = {r["channel"]: r for r in rows}
        self.assertEqual(by["website"]["buyers"], 2)
        self.assertEqual(by["website"]["won"], 1)
        self.assertEqual(by["instagram"]["won"], 2)
        self.assertEqual(rows[0]["win_rank"], 1)

    def test_monthly_lag_mom(self):
        rows = query.monthly(self.con)
        self.assertEqual([r["month"] for r in rows],
                         ["2026-10", "2026-11", "2026-12"])
        self.assertIsNone(rows[0]["inquiries_mom_pct"])
        self.assertEqual(rows[1]["inquiries_delta"], 3)
        self.assertEqual(rows[1]["inquiries_mom_pct"], 150.0)

    def test_tiers_case_rank_ntile(self):
        rows = query.tiers(self.con)
        self.assertEqual(rows[0]["name"], "Kilima Truck Parts")
        self.assertEqual(rows[0]["tier"], "A")
        self.assertEqual(rows[0]["won_rank"], 1)
        self.assertIn(rows[0]["quartile"], (1, 2, 3, 4))
        quiet = next(r for r in rows if r["name"] == "Quiet Buyer Ltd")
        self.assertEqual(quiet["tier"], "D")

    def test_quality_catches_holes(self):
        q = query.quality(self.con)
        self.assertEqual(q["buyers_missing_channel"], 1)
        self.assertEqual(q["inquiries_missing_amount"], 2)
        self.assertEqual(q["inquiries_missing_qty"], 1)
        self.assertEqual(q["inquiries_orphan_buyer"], 1)
        self.assertEqual(q["won_without_amount"], 0)

    def test_quality_duplicate_and_anomaly(self):
        data = {"buyers": [{"id": 1, "name": "Dup", "country": "X",
                            "channel": "website"},
                           {"id": 2, "name": "Dup", "country": "Y",
                            "channel": "website"}],
                "inquiries": [{"id": 1, "buyer_id": 1, "month": "2026-11",
                               "stage": "won", "qty_pcs": 10,
                               "amount_usd": -5},
                              {"id": 2, "buyer_id": 1, "month": "2026-11",
                               "stage": "weird", "qty_pcs": 10,
                               "amount_usd": 100}]}
        q = query.quality(query.connect(data))
        self.assertEqual(q["duplicate_buyer_names"], 1)
        self.assertEqual(q["negative_or_zero_amount"], 1)
        self.assertEqual(q["inquiries_unknown_stage"], 1)
        self.assertEqual(q["won_without_amount"], 1)

    def test_explain_uses_index(self):
        plan = " ".join(query.explain(self.con))
        self.assertIn("INDEX", plan.upper())

    def test_report_all_and_unknown(self):
        r = query.report(DATA, "all")
        self.assertEqual(sorted(r), sorted(query.REPORTS))
        with self.assertRaises(ValueError):
            query.report(DATA, "nope")

    def test_to_csv_list_report(self):
        rows = list(csv.DictReader(io.StringIO(
            query.to_csv(query.channel(self.con)))))
        self.assertEqual(rows[0]["channel"], "instagram")
        self.assertEqual(rows[0]["won"], "2")

    def test_to_csv_quality_dict_and_none_cells(self):
        rows = list(csv.DictReader(io.StringIO(
            query.to_csv(query.quality(self.con)))))
        self.assertEqual({r["check"]: r["count"] for r in rows}
                         ["buyers_missing_channel"], "1")
        monthly = query.to_csv(query.monthly(self.con))
        self.assertNotIn("None", monthly)  # first month has no delta

    def test_to_csv_empty(self):
        self.assertEqual(query.to_csv([]), "")
        self.assertEqual(
            query.to_csv([], query.COLUMNS["funnel"]),
            "stage,n,pct_of_total\n")

    def test_empty_data_report_shapes(self):
        # Day one the list is empty; every report must still return
        # its pinned shape instead of crashing the pipeline.
        r = query.report({"buyers": [], "inquiries": []})
        self.assertEqual(r["funnel"], [])
        self.assertEqual(r["channel"], [])
        self.assertEqual(r["monthly"], [])
        self.assertEqual(r["tiers"], [])
        self.assertEqual(len(r["quality"]), 8)
        self.assertTrue(all(v == 0 for v in r["quality"].values()))

    def test_buyers_without_inquiries_shapes(self):
        r = query.report({"buyers": [{"id": 1, "name": "A",
                                      "country": "KE",
                                      "channel": "web"}],
                          "inquiries": []})
        self.assertEqual(r["funnel"], [])
        self.assertEqual(r["channel"][0]["buyers"], 1)
        self.assertIsNone(r["channel"][0]["win_pct"])
        self.assertEqual(r["tiers"][0]["tier"], "D")
        for name, cols in query.COLUMNS.items():
            if r[name]:
                self.assertEqual(list(r[name][0]), cols)

    def test_bad_input_shape(self):
        with self.assertRaises(ValueError):
            query.connect({"buyers": []})



class TestQueryLimit(unittest.TestCase):
    def test_limit_caps_list_reports_only(self):
        r = query.report(DATA, "all", limit=2)
        self.assertEqual(len(r["tiers"]), 2)
        self.assertIsInstance(r["quality"], dict)
        self.assertEqual(len(r["quality"]), 8)

    def test_truncate_reports_what_was_cut(self):
        capped, truncated = query.truncate(
            query.report(DATA, "tiers"), 2)
        self.assertEqual(len(capped["tiers"]), 2)
        self.assertEqual(truncated["tiers"][0], 2)
        self.assertGreater(truncated["tiers"][1], 2)

    def test_bad_limit_rejected(self):
        for bad in (0, -1, True, "2"):
            with self.assertRaises(ValueError):
                query.report(DATA, "tiers", limit=bad)


if __name__ == "__main__":
    unittest.main()
