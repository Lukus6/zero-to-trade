import unittest

from tradekit import dedup


def buyer(name, country="Kenya", **kw):
    b = {"name": name, "country": country, "categories": ["TBR"],
         "sizes": [], "certs_required": [], "description": "",
         "contacts": []}
    b.update(kw)
    return b


class NormalizeTest(unittest.TestCase):
    def test_legal_suffix_and_punctuation(self):
        self.assertEqual(dedup.normalize_name("Kilima Truck Parts Ltd."),
                         "kilima truck parts")
        self.assertEqual(dedup.normalize_name("Kilima Truck Parts, LLC"),
                         "kilima truck parts")

    def test_accents_and_ampersand(self):
        self.assertEqual(dedup.normalize_name("Société A & B GmbH"),
                         "societe a and b")


class PairTest(unittest.TestCase):
    def test_same_name_same_country(self):
        a = buyer("Kilima Truck Parts Ltd")
        b = buyer("KILIMA TRUCK PARTS")
        self.assertEqual(dedup.pair_reason(a, b), "same name")

    def test_same_name_other_country_does_not_merge(self):
        a = buyer("Kilima Truck Parts", "Kenya")
        b = buyer("Kilima Truck Parts", "Tanzania")
        self.assertIsNone(dedup.pair_reason(a, b))

    def test_generic_name_alone_does_not_merge(self):
        a = buyer("Truck Parts Ltd")
        b = buyer("Truck Parts LLC")
        self.assertIsNone(dedup.pair_reason(a, b))

    def test_shared_domain_merges_trading_name(self):
        a = buyer("Kilima Truck Parts", contacts=[
            {"type": "email", "value": "sales@kilima.example",
             "source": "website"}])
        b = buyer("KTP East Africa", contacts=[
            {"type": "email", "value": "info@kilima.example",
             "source": "exhibitor list"}])
        self.assertIn("same domain", dedup.pair_reason(a, b))

    def test_free_mail_domain_does_not_merge(self):
        a = buyer("Alpha Tyres", contacts=[
            {"type": "email", "value": "alpha@gmail" + ".com", "source": "x"}])
        b = buyer("Beta Tyres", contacts=[
            {"type": "email", "value": "beta@gmail" + ".com", "source": "x"}])
        self.assertIsNone(dedup.pair_reason(a, b))

    def test_shared_phone_merges(self):
        a = buyer("Alpha Tyres", contacts=[
            {"type": "phone", "value": "+254 700 111 222", "source": "x"}])
        b = buyer("Alpha Tire Co", contacts=[
            {"type": "whatsapp", "value": "254700111222", "source": "x"}])
        self.assertEqual(dedup.pair_reason(a, b), "same phone")

    def test_similar_but_distinct_stays_apart(self):
        a = buyer("Kilima Truck Parts")
        b = buyer("Kilima Tyre Centre")
        self.assertIsNone(dedup.pair_reason(a, b))


class MergeTest(unittest.TestCase):
    def test_merge_unions_and_reports_conflict(self):
        a = buyer("Kilima Truck Parts Ltd", sizes=["12R22.5"],
                  price_band="budget", typical_order_containers=4,
                  description="short",
                  contacts=[{"type": "email",
                             "value": "sales@kilima.example",
                             "source": "website"}])
        b = buyer("Kilima Truck Parts", sizes=["315/80R22.5"],
                  price_band="mid", typical_order_containers=6,
                  description="a much longer description of the buyer",
                  contacts=[{"type": "email",
                             "value": "sales@kilima.example",
                             "source": "website"},
                            {"type": "phone", "value": "+000 1",
                             "source": "fair"}])
        merged, report = dedup.dedupe([a, b])
        self.assertEqual(len(merged), 1)
        m = merged[0]
        self.assertEqual(sorted(m["sizes"]), ["12R22.5", "315/80R22.5"])
        self.assertEqual(m["typical_order_containers"], 6)
        self.assertEqual(len(m["contacts"]), 2)
        self.assertEqual(m["merged_from"], 2)
        self.assertIn("Kilima Truck Parts Ltd", m["aliases"] +
                      [m["name"]])
        self.assertTrue(any("price_band" in c
                            for c in report[0]["conflicts"]))

    def test_transitive_group(self):
        a = buyer("Alpha Tyres Ltd", contacts=[
            {"type": "email", "value": "a@alpha.example", "source": "x"}])
        b = buyer("Alpha Tyres", contacts=[
            {"type": "phone", "value": "+254 700 111 222", "source": "x"}])
        c = buyer("Alpha East", contacts=[
            {"type": "phone", "value": "254700111222", "source": "x"}])
        merged, report = dedup.dedupe([a, b, c])
        self.assertEqual(len(merged), 1)
        self.assertEqual(report[0]["merged_from"], 3)

    def test_placeholder_phone_does_not_merge(self):
        rows = [buyer("Alpha Tyres", contacts=[
                    {"type": "phone", "value": "+000 0000 0000",
                     "source": "x"}]),
                buyer("Beta Motors", "Uganda", contacts=[
                    {"type": "phone", "value": "+000 0000 0000",
                     "source": "x"}])]
        merged, report = dedup.dedupe(rows)
        self.assertEqual(len(merged), 2)
        self.assertEqual(report, [])

    def test_shared_switchboard_does_not_merge(self):
        phone = {"type": "phone", "value": "+254 700 999 888",
                 "source": "x"}
        rows = [buyer(n, contacts=[dict(phone)]) for n in
                ("Alpha Tyres", "Beta Motors", "Gamma Wheels")]
        merged, report = dedup.dedupe(rows)
        self.assertEqual(len(merged), 3)
        self.assertEqual(report, [])

    def test_report_carries_source_indices(self):
        rows = [buyer("Alpha Tyres"), buyer("Beta Motors", "Uganda"),
                buyer("ALPHA TYRES LTD")]
        merged, report = dedup.dedupe(rows)
        self.assertEqual(len(merged), 2)
        self.assertEqual(report[0]["source_indices"], [0, 2])

    def test_no_duplicates_passthrough(self):
        rows = [buyer("Alpha Tyres"), buyer("Beta Motors", "Uganda")]
        merged, report = dedup.dedupe(rows)
        self.assertEqual(len(merged), 2)
        self.assertEqual(report, [])


if __name__ == "__main__":
    unittest.main()
