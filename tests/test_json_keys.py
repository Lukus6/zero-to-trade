"""Pin the top-level --json key set of every command that has one.

Downstream scripts read these keys by name; a renamed or dropped
key breaks them silently. Adding a key is fine but must be a
deliberate edit here, in the same commit, so the change is visible
in review. To update: run the command, check the new key is meant
to be public, then edit EXPECTED below.
"""
import contextlib
import io
import json
import sys
import unittest

from tradekit import cli

# command -> (argv, stdin, expected top-level keys)
# List outputs are pinned by the keys of their first row.
CASES = {
    "match": (["match", "data/profile.example.json",
               "data/buyers.example.json", "--json"], "",
              ["contacts", "country", "name", "reasons", "score"]),
    "dedupe": (["dedupe", "data/buyers.example.json", "--json"], "",
               ["buyers", "merged_groups"]),
    "inquiry": (["inquiry", "--json"],
                "12R22.5 500 pcs CIF Lagos T/T",
                ["conflicts", "fields", "follow_up", "missing",
                 "score", "spans"]),
    "quote": (["quote", "--exw", "100", "--qty", "10", "--json"], "",
              ["CFR", "CIF", "EXW", "FOB", "insurance_unit"]),
    "load": (["load", "12R22.5", "40HQ", "--json"], "",
             ["calibrated", "container", "geometric_pcs", "pattern",
              "pcs", "size"]),
    "hs": (["hs", "new truck tyre", "--json"], "",
           ["code", "confidence", "description", "why"]),
    "size": (["size", "12R22.5", "--json"], "",
             ["diameter_mm", "nearest", "rim_in", "size", "system",
              "width_mm"]),
    "query": (["query", "data/query.example.json", "--json"], "",
              ["channel", "funnel", "monthly", "quality", "tiers"]),
    "agent": (["agent", "Acme", "--json"], "",
              ["blocked", "calls", "check", "client", "errors",
               "est_cost", "est_tokens", "executed", "plan",
               "proposed", "stage"]),
    "signal": (["signal", "data/signals.example.json", "--json"], "",
               ["channel", "country", "decision_maker", "event",
                "excluded", "name", "reasons", "score"]),
}


def run_json(argv, stdin):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cli.main(argv)
    finally:
        sys.stdin = old
    assert code == 0, (argv, code, err.getvalue())
    return json.loads(out.getvalue())


class TestJsonKeys(unittest.TestCase):
    def test_top_level_key_sets_pinned(self):
        for name, (argv, stdin, expected) in CASES.items():
            with self.subTest(command=name):
                data = run_json(argv, stdin)
                row = data[0] if isinstance(data, list) else data
                self.assertEqual(sorted(row), sorted(expected))

    def test_every_json_command_is_covered(self):
        # If a command gains --json, it must join CASES above.
        parser = cli.build_parser()
        with_json = set()
        for action in parser._subparsers._group_actions:
            for name, subparser in action.choices.items():
                opts = {o for a in subparser._actions
                        for o in a.option_strings}
                if "--json" in opts:
                    with_json.add(name)
        self.assertEqual(with_json, set(CASES))


if __name__ == "__main__":
    unittest.main()
