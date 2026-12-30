import contextlib
import io
import json
import unittest

from tradekit import cli, load, quote


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCliErrors(unittest.TestCase):
    def test_missing_file_is_one_line_error(self):
        code, _, err = run(["match", "nope.json", "also-nope.json"])
        self.assertEqual(code, 2)
        self.assertIn("error: no such file: nope.json", err)
        self.assertNotIn("Traceback", err)

    def test_negative_quote_rejected(self):
        code, _, err = run(["quote", "--exw", "-5", "--qty", "10"])
        self.assertEqual(code, 2)
        self.assertIn("must not be negative", err)

    def test_size_command_ok(self):
        code, out, _ = run(["size", "12R22.5"])
        self.assertEqual(code, 0)
        self.assertIn("315/80R22.5", out)

    def test_mcp_self_check_command(self):
        code, out, _ = run(["mcp", "--self-check"])
        self.assertEqual(code, 0)
        self.assertIn("ok   initialize", out)
        self.assertNotIn("FAIL", out)

    def test_counter_qty_must_be_positive(self):
        with self.assertRaises(ValueError):
            quote.counter(135, "CIF", 104, 0)

    def test_load_unit_kg_must_be_positive(self):
        with self.assertRaises(ValueError):
            load.plan("315/80R22.5", "40HQ", unit_kg=0)

    def test_every_command_bad_input_exits_2_no_traceback(self):
        # Scripts calling the CLI judge success by exit code. Every
        # command, given a missing file / bad value / missing
        # required argument, must exit 2 with a readable error --
        # never a traceback, never exit 1, never silent success.
        # argparse errors raise SystemExit(2); handled errors
        # return 2. Both count, anything else fails here.
        cases = [
            ["match", "nope.json", "also-nope.json"],
            ["inquiry", "nope.txt"],
            ["quote", "--exw", "100"],               # no --qty
            ["quote", "--exw", "abc", "--qty", "10"],
            ["load", "notsize", "40HQ"],
            ["load", "12R22.5", "BADBOX"],
            ["pi", "nope.json"],
            ["hs"],                                  # no description
            ["size", "notsize"],
            ["query", "nope.json"],
            ["query", "data/query.example.json", "--csv", "--json"],
            ["mcp", "--bogus-flag"],
            ["agent"],                               # no client
            ["dedupe", "nope.json"],
            ["dedupe", "data/buyers.example.json", "--threshold", "2"],
            ["signal", "nope.json"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                out, err = io.StringIO(), io.StringIO()
                try:
                    with contextlib.redirect_stdout(out), \
                            contextlib.redirect_stderr(err):
                        code = cli.main(argv)
                except SystemExit as e:
                    code = e.code
                self.assertEqual(code, 2)
                self.assertNotIn("Traceback", err.getvalue())

    def test_json_mode_errors_are_json_on_stdout(self):
        # A script in --json mode parses stdout; an error there must
        # be JSON too, with the exit code still 2. Covers a handled
        # error, a usage error, and an argparse type error.
        cases = [
            ["match", "nope.json", "also-nope.json", "--json"],
            ["quote", "--json"],                    # no --exw/--offer
            ["quote", "--exw", "abc", "--qty", "1", "--json"],
            ["dedupe", "data/buyers.example.json",
             "--threshold", "2", "--json"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                out, err = io.StringIO(), io.StringIO()
                try:
                    with contextlib.redirect_stdout(out), \
                            contextlib.redirect_stderr(err):
                        code = cli.main(argv)
                except SystemExit as e:
                    code = e.code
                self.assertEqual(code, 2)
                self.assertIn("error", json.loads(out.getvalue()))

    def test_text_mode_errors_stay_on_stderr(self):
        out, err = io.StringIO(), io.StringIO()
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                cli.main(["quote"])
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("error: quote needs --exw or --offer",
                      err.getvalue())


if __name__ == "__main__":
    unittest.main()
