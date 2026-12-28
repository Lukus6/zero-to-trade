"""docs/evidence.md is the page sent to readers; it must match a
fresh render from the code, or its numbers are hand-typed again."""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _evidence():
    spec = importlib.util.spec_from_file_location(
        "evidence", os.path.join(ROOT, "eval", "evidence.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class EvidencePageTest(unittest.TestCase):
    def test_committed_page_matches_fresh_render(self):
        with open(os.path.join(ROOT, "docs", "evidence.md"),
                  encoding="utf-8") as f:
            committed = f.read()
        self.assertEqual(committed, _evidence().render())

    def test_committed_html_matches_fresh_render(self):
        with open(os.path.join(ROOT, "docs", "evidence.html"),
                  encoding="utf-8") as f:
            committed = f.read()
        fresh = _evidence().render_html()
        self.assertEqual(committed, fresh)
        self.assertIn("No real users yet", fresh)
        self.assertNotIn("<script", fresh)

    def test_page_shows_extraction_by_field(self):
        ev = _evidence()
        for page in (ev.render(), ev.render_html()):
            self.assertIn("quantity", page)
            self.assertIn("load_index", page)
            self.assertIn("proves little", page)

    def test_page_shows_dataset_fingerprints(self):
        ev = _evidence()
        spec = importlib.util.spec_from_file_location(
            "run_eval", os.path.join(ROOT, "eval", "run_eval.py"))
        run_eval = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_eval)
        for page in (ev.render(), ev.render_html()):
            self.assertIn("Dataset fingerprints", page)
            for fp in run_eval.dataset_fingerprints().values():
                self.assertIn(fp, page)

    def test_page_states_its_limits(self):
        page = _evidence().render()
        self.assertIn("training-set score", page)
        self.assertIn("No real users yet", page)


if __name__ == "__main__":
    unittest.main()
