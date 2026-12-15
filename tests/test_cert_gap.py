import contextlib
import io
import pathlib
import re
import unittest

import tradekit
from tradekit import cli, inquiry

ROOT = pathlib.Path(__file__).resolve().parent.parent


class CertificateGap(unittest.TestCase):
    def test_missing_certificate_is_named(self):
        r = inquiry.check(
            "12R22.5 one container to Santos, INMETRO required",
            profile={"certs": ["GCC", "SONCAP", "DOT"]})
        self.assertEqual(r["certificate_gap"]["required"], ["INMETRO"])
        self.assertEqual(r["certificate_gap"]["missing"], ["INMETRO"])

    def test_held_certificate_leaves_no_gap(self):
        gap = inquiry.certificate_gap(
            "need SONCAP and GCC", {"certs": ["gcc", "soncap"]})
        self.assertEqual(gap["missing"], [])
        self.assertEqual(gap["held"], ["GCC", "SONCAP"])

    def test_e_mark_in_profile_counts_as_ece(self):
        gap = inquiry.certificate_gap(
            "ECE required", {"certs": ["E-mark"]})
        self.assertEqual(gap["missing"], [])

    def test_no_profile_no_gap_key(self):
        self.assertNotIn("certificate_gap", inquiry.check("12R22.5"))

    def test_no_certificates_named_no_gap(self):
        gap = inquiry.certificate_gap("price for 12R22.5", {"certs": []})
        self.assertEqual(gap, {"required": [], "held": [], "missing": []})


class VersionAndExitCodes(unittest.TestCase):
    def test_version_flag_prints_package_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                cli.main(["--version"])
        self.assertEqual(cm.exception.code, 0)
        self.assertEqual(out.getvalue().strip(),
                         f"tradekit {tradekit.__version__}")

    def test_changelog_top_entry_matches_version(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        m = re.search(r"^## (\d+\.\d+\.\d+) ", text, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), tradekit.__version__)

    def test_bad_input_exits_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.main(["match", "no-such-profile.json",
                             "no-such-buyers.json"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
