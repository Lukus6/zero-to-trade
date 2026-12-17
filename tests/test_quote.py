import contextlib
import io
import json
import unittest

from tradekit import cli

from tradekit.quote import breakeven_qty, counter, ladder

COSTS = dict(inland_total=350, port_total=420, freight_total=4200, insurance_rate=0.003)


class QuoteTest(unittest.TestCase):
    def test_ladder_is_monotonic(self):
        r = ladder(118, 240, **COSTS)
        self.assertLess(r["EXW"], r["FOB"])
        self.assertLess(r["FOB"], r["CFR"])
        self.assertLess(r["CFR"], r["CIF"])

    def test_fob_spreads_shipment_costs(self):
        self.assertAlmostEqual(ladder(100, 100, inland_total=200, port_total=300)["FOB"], 105.0)

    def test_cif_insurance_formula(self):
        r = ladder(100, 1, freight_total=0, insurance_rate=0.01)
        self.assertAlmostEqual(r["CIF"], round(100 / (1 - 0.011), 2))

    def test_counter_roundtrip(self):
        # accepting our own CIF price should leave exactly the EXW margin
        r = ladder(118, 240, **COSTS)
        c = counter(r["CIF"], "CIF", unit_cost=104, qty=240, **COSTS)
        self.assertAlmostEqual(c["profit_unit"], 14, delta=0.05)

    def test_counter_fob_ignores_freight(self):
        a = counter(120, "FOB", 100, 10, freight_total=999)
        self.assertEqual(a["profit_unit"], 20)

    def test_breakeven_cif(self):
        r = breakeven_qty(120, "CIF", 100, **COSTS)
        self.assertTrue(r["possible"])
        self.assertEqual(r["breakeven_qty"], 254)
        # one tyre less loses money, the break-even quantity does not
        self.assertLess(counter(120, "CIF", 100, 253, **COSTS)["profit_total"], 0)
        self.assertGreaterEqual(
            counter(120, "CIF", 100, 254, **COSTS)["profit_total"], 0)

    def test_breakeven_impossible_below_cost(self):
        r = breakeven_qty(99, "CIF", 100, freight_total=4200)
        self.assertFalse(r["possible"])
        self.assertIsNone(r["breakeven_qty"])

    def test_breakeven_fob_ignores_freight(self):
        a = breakeven_qty(120, "FOB", 100, inland_total=350,
                          port_total=420, freight_total=99999)
        self.assertEqual(a["fixed_total"], 770)
        self.assertEqual(a["breakeven_qty"], 39)  # ceil(770 / 20)

    def test_breakeven_no_fixed_costs(self):
        self.assertEqual(breakeven_qty(120, "EXW", 100)["breakeven_qty"], 1)
        with self.assertRaises(ValueError):
            breakeven_qty(120, "DDP", 100)

    def test_validation(self):
        with self.assertRaises(ValueError):
            ladder(100, 0)
        with self.assertRaises(ValueError):
            ladder(100, 1, insurance_rate=0.3)
        with self.assertRaises(ValueError):
            counter(100, "DDP", 50, 1)


if __name__ == "__main__":
    unittest.main()


class QuoteJsonCliTest(unittest.TestCase):
    def _run(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(argv), 0)
        return json.loads(out.getvalue())

    def test_ladder_json(self):
        r = self._run(["quote", "--exw", "118", "--qty", "240",
                       "--freight", "4200", "--insurance", "0.003",
                       "--json"])
        self.assertEqual(r["EXW"], 118.0)
        self.assertGreater(r["CIF"], r["CFR"])

    def test_counter_json(self):
        r = self._run(["quote", "--offer", "135", "--cost", "104",
                       "--qty", "240", "--json"])
        self.assertEqual(r["profit_unit"], 31.0)
        self.assertEqual(r["profit_total"], 7440.0)

    def test_breakeven_json(self):
        r = self._run(["quote", "--offer", "120", "--cost", "100",
                       "--breakeven", "--freight", "4200", "--json"])
        self.assertTrue(r["possible"])
        self.assertEqual(r["breakeven_qty"], 210)
