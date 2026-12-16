import importlib.util
import json
import os
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
spec = importlib.util.spec_from_file_location(
    "run_eval", os.path.join(ROOT, "eval", "run_eval.py"))
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


class EvalGateTest(unittest.TestCase):
    def test_current_metrics_meet_baseline(self):
        baseline = json.load(open(os.path.join(ROOT, "eval", "baseline.json")))
        self.assertEqual(run_eval.check(run_eval.metrics(), baseline), [])

    def test_below_floor_fails(self):
        fails = run_eval.check({"extract_recall": 0.5},
                               {"extract_recall": 0.98})
        self.assertEqual(len(fails), 1)
        self.assertIn("below floor", fails[0])

    def test_unmeasured_metric_fails_and_note_ignored(self):
        fails = run_eval.check({}, {"_note": "x", "match_rules_p_at_5": 1.0})
        self.assertEqual(fails, ["match_rules_p_at_5: not measured"])


if __name__ == "__main__":
    unittest.main()
