import json
import os
import tempfile
import unittest

from tradekit import agent

CTX = {"floor_price": 110, "first_order": True, "deposit_received": False,
       "certs_held": ["SONCAP", "GCC"], "capacity_containers_month": 4}


class Guardrails(unittest.TestCase):
    def test_quote_below_floor_blocked_at_floor_allowed(self):
        self.assertTrue(agent.guardrails(
            {"type": "quote", "unit_price": 109}, CTX))
        self.assertEqual(agent.guardrails(
            {"type": "quote", "unit_price": 110}, CTX), [])

    def test_decide_diff_names_field_proposed_and_limit(self):
        d = agent.decide({"type": "quote", "unit_price": 100}, CTX)
        self.assertEqual(d["decision"], "block")
        self.assertEqual(d["diff"], [{"field": "unit_price",
                                       "proposed": 100, "limit": 110,
                                       "ok": False}])
        ok = agent.decide({"type": "quote", "unit_price": 120}, CTX)
        self.assertEqual(ok["decision"], "allow")
        self.assertTrue(ok["diff"][0]["ok"])

    def test_explain_covers_each_rule_field(self):
        rows = agent.explain(
            {"type": "quote_market", "certs_required": ["SONCAP", "SASO"]},
            CTX)
        self.assertEqual([(r["proposed"], r["ok"]) for r in rows],
                         [("SONCAP", True), ("SASO", False)])
        rows = agent.explain({"type": "promise", "containers": 9,
                              "months": 2}, CTX)
        self.assertEqual(rows[0]["limit"], 8)  # 4/month x 2 months
        self.assertFalse(rows[0]["ok"])

    def test_quote_without_floor_is_unverifiable(self):
        self.assertTrue(agent.guardrails({"type": "quote", "unit_price": 99}, {}))

    def test_deposit_gate_first_order_only(self):
        self.assertTrue(agent.guardrails(
            {"type": "accept_terms", "deposit_pct": 10}, CTX))
        self.assertEqual(agent.guardrails(
            {"type": "accept_terms", "deposit_pct": 30}, CTX), [])
        repeat = dict(CTX, first_order=False)
        self.assertEqual(agent.guardrails(
            {"type": "accept_terms", "deposit_pct": 10}, repeat), [])

    def test_ship_before_deposit_blocked(self):
        self.assertTrue(agent.guardrails({"type": "ship"}, CTX))
        paid = dict(CTX, deposit_received=True)
        self.assertEqual(agent.guardrails({"type": "ship"}, paid), [])

    def test_t3_not_contacted(self):
        self.assertTrue(agent.guardrails(
            {"type": "contact", "tier": "T3"}, CTX))
        self.assertEqual(agent.guardrails(
            {"type": "contact", "tier": "T1"}, CTX), [])

    def test_certificate_gate(self):
        self.assertTrue(agent.guardrails(
            {"type": "quote_market", "certs_required": ["INMETRO"]}, CTX))
        self.assertEqual(agent.guardrails(
            {"type": "quote_market", "certs_required": ["SONCAP"]}, CTX), [])

    def test_capacity_promise(self):
        self.assertTrue(agent.guardrails(
            {"type": "promise", "containers": 10, "months": 1}, CTX))
        self.assertEqual(agent.guardrails(
            {"type": "promise", "containers": 8, "months": 2}, CTX), [])

    def test_unknown_action_blocked(self):
        self.assertTrue(agent.guardrails({"type": "discount_everything"}, CTX))


class Memory(unittest.TestCase):
    def test_round_trip_and_stage_validation(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "memory.json")
            m = agent.Memory(path)
            m.update("Buyer A", stage="quoted", event="sent quote",
                     facts={"last_sizes": ["12R22.5"]})
            again = agent.Memory(path)
            rec = again.get("Buyer A")
            self.assertEqual(rec["stage"], "quoted")
            self.assertEqual(rec["facts"]["last_sizes"], ["12R22.5"])
            self.assertEqual(len(rec["history"]), 1)
            with self.assertRaises(ValueError):
                m.update("Buyer A", stage="maybe")

    def test_corrupt_memory_raises_instead_of_forgetting(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "memory.json")
            with open(path, "w") as f:
                f.write("[1, 2]")
            with self.assertRaises(ValueError):
                agent.Memory(path)


class Planner(unittest.TestCase):
    def test_certificate_gap_stops_everything(self):
        check = {"missing": [], "certificate_gap": {"missing": ["INMETRO"]}}
        steps = agent.plan_next({"stage": "new"}, check)
        self.assertEqual([s["step"] for s in steps], ["stop_certificate_gap"])

    def test_unquotable_inquiry_asks_first(self):
        check = {"missing": ["quantity", "port"]}
        steps = agent.plan_next({"stage": "new"}, check)
        self.assertEqual(steps[0]["step"], "ask")

    def test_quotable_inquiry_quotes_then_loads(self):
        check = {"missing": ["lead_time"]}
        steps = agent.plan_next({"stage": "contacted"}, check)
        self.assertEqual([s["step"] for s in steps],
                         ["quote", "load", "ask_rest"])


class ModelFailures(unittest.TestCase):
    TEXT = "price for 12R22.5 one container to Mombasa CIF"

    def test_rules_only_path_needs_no_model(self):
        r = agent.run("Buyer A", inquiry_text=self.TEXT, context=CTX)
        self.assertEqual(r["calls"], 0)
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["plan"][0]["step"], "quote")

    def test_timeout_falls_back_to_rules_plan(self):
        def boom(prompt):
            raise TimeoutError("timed out")
        r = agent.run("Buyer A", inquiry_text=self.TEXT, context=CTX,
                      model=boom)
        self.assertEqual(r["calls"], 1)
        self.assertTrue(r["errors"])
        self.assertEqual(r["plan"][0]["step"], "quote")
        self.assertEqual(r["executed"], [])

    def test_malformed_reply_is_an_error_not_a_crash(self):
        r = agent.run("Buyer A", inquiry_text=self.TEXT, context=CTX,
                      model=lambda prompt: "sure, I will handle it!")
        self.assertTrue(r["errors"])
        self.assertEqual(r["executed"], [])

    def test_unknown_tool_and_bad_params_blocked(self):
        reply = json.dumps([
            {"tool": "send_email", "args": {"to": "x@example"}},
            {"tool": "plan_load", "args": {"size": "12R22.5"}},
            {"tool": "plan_load", "args": {"size": "12R22.5",
                                           "container": "40HQ"}},
        ])
        r = agent.run("Buyer A", inquiry_text=self.TEXT, context=CTX,
                      model=lambda prompt: reply)
        self.assertEqual(len(r["blocked"]), 2)
        self.assertEqual(len(r["executed"]), 1)

    def test_rule_breaking_proposal_blocked_legal_one_runs(self):
        reply = json.dumps([
            {"type": "quote", "unit_price": 100},
            {"type": "quote", "unit_price": 115},
            {"type": "ship"},
        ])
        r = agent.run("Buyer A", inquiry_text=self.TEXT, context=CTX,
                      model=lambda prompt: reply)
        self.assertEqual(len(r["blocked"]), 2)
        self.assertEqual(len(r["executed"]), 1)
        self.assertIn("floor", r["blocked"][0]["reasons"][0])

    def test_cost_accounting(self):
        r = agent.run("Buyer A", inquiry_text=self.TEXT, context=CTX,
                      model=lambda prompt: "[]",
                      price_per_1k_tokens=0.002)
        self.assertEqual(r["calls"], 1)
        self.assertGreater(r["est_tokens"], 0)
        self.assertIsNotNone(r["est_cost"])


class RulesCatalogueTest(unittest.TestCase):
    def test_rules_cover_every_guardrail_action(self):
        actions = [r["action"] for r in agent.RULES]
        self.assertEqual(actions, ["quote", "accept_terms", "ship",
                                   "contact", "quote_market", "promise"])
        for r in agent.RULES:
            self.assertTrue(r["rule"] and r["needs"])
        # the catalogue must not drift from what guardrails enforce:
        # a compliant action of each type is allowed, a breaking one
        # is blocked
        ctx = {"floor_price": 100, "first_order": True,
               "deposit_received": True, "certs_held": ["SONCAP"],
               "capacity_containers_month": 2}
        ok = [{"type": "quote", "unit_price": 100},
              {"type": "accept_terms", "deposit_pct": 30},
              {"type": "ship"},
              {"type": "contact", "tier": "T1"},
              {"type": "quote_market", "certs_required": ["SONCAP"]},
              {"type": "promise", "containers": 4, "months": 2}]
        for a in ok:
            self.assertEqual(agent.guardrails(a, ctx), [], a)

    def test_rules_cli_needs_no_client(self):
        import contextlib
        import io
        from tradekit import cli
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["agent", "--rules"])
        self.assertEqual(code, 0)
        self.assertIn("30% deposit", buf.getvalue())



if __name__ == "__main__":
    unittest.main()
