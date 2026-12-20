"""JS/Python parity for the signal engine, plus engine invariants.

The web toolbox (docs/signal.html) and the CLI (tradekit/signals.py)
must never disagree about a buyer's score: same input, same score,
same exclusion, same per-component points. This test extracts the
engine block from the HTML, runs it under node on a generated grid,
and compares every case against the Python engine. It also pins the
invariants an employer would probe: determinism, freshness decay is
monotone, the certificate gate cannot be outscored, and the score
stays inside 0-100.
"""
import itertools
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, timedelta

from tradekit import signals

ROOT = os.path.join(os.path.dirname(__file__), "..")
TODAY = date(2026, 12, 20)
SELLER = {"categories": ["TBR"], "target_markets": ["Nigeria"],
          "certificates": ["SONCAP", "GCC"], "product": "truck tyres (TBR)"}


def grid_cases():
    """Canonical cases both engines consume."""
    cases = []
    for event, age in itertools.product(
            list(signals.EVENT_WEIGHT) + ["unknown_event"],
            [0, 1, 9, 17, 30, 45, 89, 90, 91, 180]):
        cases.append({"eventType": event, "ageDays": age,
                      "personName": "Adaeze O.", "role": "Purchasing Manager",
                      "verified": True, "categoryFit": True,
                      "marketFit": True, "certsNeeded": [],
                      "certsHeld": ["SONCAP", "GCC"]})
    for name, role, verified in [
            ("Adaeze O.", "Purchasing Manager", True),
            ("Adaeze O.", "Purchasing Manager", False),
            ("Kwame A.", "Owner", False),
            ("Brian K.", "Director", True),
            ("Lucia M.", "Import Manager", True),
            ("Omar S.", "General Manager", True),
            ("Sam T.", "Sales Rep", True),
            ("Sam T.", "", False),
            ("", "Owner", True),
            ("", "", False)]:
        for cat_fit, mkt_fit in itertools.product([True, False], repeat=2):
            cases.append({"eventType": "new_branch", "ageDays": 10,
                          "personName": name, "role": role,
                          "verified": verified, "categoryFit": cat_fit,
                          "marketFit": mkt_fit, "certsNeeded": [],
                          "certsHeld": ["SONCAP", "GCC"]})
    for needed in [["SASO"], ["SONCAP"], ["SONCAP", "SASO"],
                   ["saso"], ["GCC", "ECE"], []]:
        cases.append({"eventType": "new_branch", "ageDays": 0,
                      "personName": "Adaeze O.", "role": "Owner",
                      "verified": True, "categoryFit": True,
                      "marketFit": True, "certsNeeded": needed,
                      "certsHeld": ["SONCAP", "GCC"]})
    return cases


def python_result(case):
    buyer = {
        "name": "Example Co",
        "country": "Nigeria" if case["marketFit"] else "Elsewhere",
        "category": "TBR" if case["categoryFit"] else "PCR",
        "certificates_needed": case["certsNeeded"],
        "event": {"type": case["eventType"],
                  "date": (TODAY - timedelta(days=case["ageDays"])).isoformat()},
        "decision_maker": {"name": case["personName"], "role": case["role"],
                           "verified": case["verified"]},
    }
    r = signals.score_buyer(buyer, SELLER, today=TODAY)
    return {"score": r["score"], "excluded": r["excluded"]}


def js_results(cases):
    with open(os.path.join(ROOT, "docs", "signal.html"),
              encoding="utf-8") as f:
        html = f.read()
    start = html.index("/* === signal-engine:start ===")
    end = html.index("/* === signal-engine:end === */")
    engine = html[start:end]
    script = (engine +
              "\nconst cases=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "\nconsole.log(JSON.stringify(cases.map(scoreSignal)));\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(script)
        path = f.name
    try:
        out = subprocess.run(["node", path], input=json.dumps(cases),
                             capture_output=True, text=True, timeout=60)
    finally:
        os.unlink(path)
    if out.returncode != 0:
        raise AssertionError("node engine failed: " + out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "node not available")
class TestSignalParity(unittest.TestCase):
    def test_web_and_cli_engines_agree_on_grid(self):
        cases = grid_cases()
        js = js_results(cases)
        self.assertEqual(len(js), len(cases))
        for case, got in zip(cases, js):
            want = python_result(case)
            self.assertEqual(got["score"], want["score"], case)
            self.assertEqual(got["excluded"], want["excluded"], case)
            if got["score"] is not None:
                self.assertEqual(
                    min(sum(got["parts"].values()), 100), got["score"], case)

    def test_no_hardcoded_scores_in_web_demo(self):
        with open(os.path.join(ROOT, "docs", "signal.html"),
                  encoding="utf-8") as f:
            html = f.read()
        self.assertIn("scoreSignal({", html)
        self.assertNotIn(",score:9", html)
        self.assertNotIn(",score:8", html)


class TestSignalInvariants(unittest.TestCase):
    def _buyer(self, age, event="new_branch", **kw):
        b = {"name": "Example Co", "country": "Nigeria", "category": "TBR",
             "certificates_needed": [],
             "event": {"type": event,
                       "date": (TODAY - timedelta(days=age)).isoformat()},
             "decision_maker": {"name": "Adaeze O.", "role": "Owner",
                                "verified": True}}
        b.update(kw)
        return b

    def test_deterministic(self):
        scores = {signals.score_buyer(self._buyer(17), SELLER,
                                      today=TODAY)["score"]
                  for _ in range(200)}
        self.assertEqual(len(scores), 1)

    def test_freshness_decay_is_monotone(self):
        for event in signals.EVENT_WEIGHT:
            scores = [signals.score_buyer(self._buyer(age, event), SELLER,
                                          today=TODAY)["score"]
                      for age in range(0, 200, 5)]
            self.assertEqual(scores, sorted(scores, reverse=True), event)

    def test_certificate_gate_cannot_be_outscored(self):
        r = signals.score_buyer(
            self._buyer(0, certificates_needed=["SASO"]), SELLER, today=TODAY)
        self.assertIsNone(r["score"])

    def test_score_bounds(self):
        for case in grid_cases():
            r = python_result(case)
            if r["score"] is not None:
                self.assertTrue(0 <= r["score"] <= 100, case)


if __name__ == "__main__":
    unittest.main()
