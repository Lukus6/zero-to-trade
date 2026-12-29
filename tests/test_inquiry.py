import unittest

from tradekit.inquiry import check, extract, extract_spans, reply_draft


class InquiryTest(unittest.TestCase):
    def test_complete_inquiry(self):
        r = check("Quote 2x40HQ 315/80R22.5 CIF Mombasa, 30% deposit T/T, ship within 30 days")
        self.assertEqual(r["score"], 100)
        self.assertEqual(r["missing"], [])
        self.assertEqual(r["fields"]["quantity"], ["2x40HQ"])

    def test_vague_inquiry_gets_questions(self):
        r = check("pls best price truck tyres")
        self.assertEqual(r["score"], 0)
        self.assertEqual(len(r["follow_up"]), 6)
        self.assertIn("destination port", reply_draft("pls best price"))

    def test_rim_size_is_not_quantity(self):
        self.assertNotIn("quantity", extract("price for 22.5 tires"))

    def test_aliases(self):
        f = extract("CNF Tema, LC at sight, 1x20GP")
        self.assertEqual(f["incoterm"], "CFR")
        self.assertEqual(f["payment"], "L/C")
        self.assertEqual(f["quantity"], ["1x20GP"])

    def test_bare_container_means_one(self):
        # No count in front: the number is the container size.
        self.assertEqual(
            extract("we need 40 feet container mixed sizes 12R22.5")
            ["quantity"], ["1x40GP"])
        self.assertEqual(
            extract("quote a 40ft HQ container CIF Mombasa")
            ["quantity"], ["1x40HQ"])
        self.assertEqual(
            extract("one 20ft container please")["quantity"], ["1x20GP"])

    def test_counted_container_not_double_counted(self):
        self.assertEqual(extract("2x40HQ CIF Mombasa")["quantity"],
                         ["2x40HQ"])
        self.assertEqual(
            extract("two 40ft containers")["quantity"], ["2x40GP"])

    def test_per_container_is_price_basis_not_quantity(self):
        self.assertNotIn("quantity",
                         extract("best price per 40HQ container"))

    def test_hc_means_hq(self):
        self.assertEqual(extract("3 x 40 HC to Jebel Ali")["quantity"], ["3x40HQ"])

    def test_dual_load_index(self):
        f = extract("315/80R22.5 152/148M, 240 pcs, CIF Mombasa")
        self.assertEqual(f["load_index"], ["152/148M"])
        self.assertEqual(f["sizes"], ["315/80R22.5"])

    def test_single_load_index_and_spacing(self):
        self.assertEqual(extract("385/65R22.5 160K trailer")["load_index"],
                         ["160K"])
        self.assertEqual(extract("156/150 L drive")["load_index"],
                         ["156/150L"])

    def test_size_is_not_a_load_index(self):
        self.assertNotIn("load_index", extract("price for 315/80R22.5"))
        self.assertNotIn("load_index", extract("12R22.5 18PR, 200 pcs"))

    def test_certificates_in_text_order(self):
        f = extract("need 315/80R22.5 SASO and GCC, SONCAP too")
        self.assertEqual(f["certificates"], ["SASO", "GCC", "SONCAP"])

    def test_emark_is_ece_and_dot_needs_uppercase(self):
        self.assertEqual(extract("E-mark needed")["certificates"], ["ECE"])
        self.assertEqual(extract("295/75R22.5 DOT")["certificates"], ["DOT"])
        self.assertNotIn("certificates", extract("price dot com catalogue"))

    def test_no_certificate_no_field(self):
        self.assertNotIn("certificates", extract("quote 12R22.5 CIF Lagos"))

    def test_spans_point_at_the_buyers_words(self):
        text = ("Quote 2x40HQ 315/80 r22.5 152/148M CNF Mombasa, "
                "SASO, 30% deposit, ship within 30 days")
        r = check(text)
        # spans cover exactly the extracted values, field by field
        for field, value in r["fields"].items():
            values = value if isinstance(value, list) else [value]
            self.assertEqual([s["value"] for s in r["spans"][field]],
                             values, field)
            for s in r["spans"][field]:
                self.assertEqual(text[s["start"]:s["end"]], s["text"],
                                 field)
        # normalised values still point at the raw mention
        self.assertEqual(r["spans"]["incoterm"][0]["text"], "CNF")
        self.assertEqual(r["fields"]["incoterm"], "CFR")
        self.assertEqual(r["spans"]["sizes"][0]["text"], "315/80 r22.5")

    def test_bare_container_span_is_the_mention(self):
        text = "we need 40 feet container mixed sizes 12R22.5"
        spans = extract_spans(text)
        self.assertEqual(spans["quantity"][0]["value"], "1x40GP")
        self.assertEqual(spans["quantity"][0]["text"],
                         "40 feet container")

    def test_complete_has_no_draft(self):
        self.assertIsNone(reply_draft("2x40HQ 12R22.5 FOB Lagos TT shipment within 10 days"))

    def test_conflicting_port_term_payment_all_listed(self):
        # Buyer changed their mind mid-email: first value stays the
        # field, the rest must surface as conflicts, not vanish.
        r = check("12R22.5 1x40HQ CIF Lagos, payment L/C at sight. "
                  "Actually ship to Apapa, FOB is fine, we pay by T/T")
        self.assertEqual(r["fields"]["port"], "Lagos")
        by_field = {c["field"]: c["values"] for c in r["conflicts"]}
        self.assertEqual(by_field, {
            "port": ["Lagos", "Apapa"],
            "incoterm": ["CIF", "FOB"],
            "payment": ["L/C", "T/T"],
        })
        self.assertTrue(any("Lagos and Apapa" in q
                            for q in r["follow_up"]))

    def test_deposit_plus_tt_is_one_arrangement_not_conflict(self):
        r = check("12R22.5 500 pcs CIF Lagos, 30% deposit balance "
                  "T/T, ship within 20 days")
        self.assertEqual(r["conflicts"], [])
        self.assertEqual(r["fields"]["payment"], "T/T deposit")

    def test_conflict_alone_still_drafts_a_question(self):
        text = ("2x40HQ 12R22.5 CIF Lagos or Apapa, T/T, "
                "shipment within 10 days")
        self.assertEqual(check(text)["missing"], [])
        draft = reply_draft(text)
        self.assertIn("Lagos and Apapa", draft)


if __name__ == "__main__":
    unittest.main()
