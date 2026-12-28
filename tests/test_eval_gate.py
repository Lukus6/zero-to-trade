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

    def test_field_counts_reconcile_with_headline(self):
        _p, _r, tp, fp, fn, _misses, _rows = run_eval.eval_extract()
        by_field = run_eval.eval_extract_by_field()
        self.assertEqual(sum(v[2] for v in by_field.values()), tp)
        self.assertEqual(sum(v[3] for v in by_field.values()), fp)
        self.assertEqual(sum(v[4] for v in by_field.values()), fn)
        # the former known miss (bare "40 feet container") is fixed;
        # quantity recall on the training set is now 1.0
        self.assertEqual(by_field["quantity"][1], 1.0)

    def test_match_top10_stable_under_shuffle(self):
        self.assertEqual(run_eval.eval_match_shuffle_stable(), 1.0)

    def test_dataset_fingerprints_are_stable_and_sensitive(self):
        fp = run_eval.dataset_fingerprints()
        self.assertEqual(set(fp), {"match", "extract", "dedupe"})
        for v in fp.values():
            self.assertRegex(v, r"^[0-9a-f]{12}$")
        self.assertEqual(fp, run_eval.dataset_fingerprints())
        # one changed byte in the labelled data changes the print
        self.assertNotEqual(run_eval._fingerprint([b"a"]),
                            run_eval._fingerprint([b"b"]))
        self.assertNotEqual(run_eval._fingerprint([b"ab", b"c"]),
                            run_eval._fingerprint([b"a", b"bc"]))

    def test_results_page_fingerprints_match_the_data(self):
        with open(os.path.join(ROOT, "eval", "RESULTS.md"),
                  encoding="utf-8") as f:
            results = f.read()
        for name, fp in run_eval.dataset_fingerprints().items():
            self.assertIn(fp, results, name)

    def test_unmeasured_metric_fails_and_note_ignored(self):
        fails = run_eval.check({}, {"_note": "x", "match_rules_p_at_5": 1.0})
        self.assertEqual(fails, ["match_rules_p_at_5: not measured"])


if __name__ == "__main__":
    unittest.main()
