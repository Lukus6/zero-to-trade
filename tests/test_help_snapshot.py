"""CLI help is the first thing a new user reads; snapshot it.

Any change to a subcommand's help text fails this test until
tests/help_snapshot.txt is regenerated on purpose:

    COLUMNS=80 python3 -m tests.test_help_snapshot --update

Width is pinned to 80 columns so the snapshot does not depend on
the terminal the tests happen to run in.
"""
import argparse
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(ROOT, "tests", "help_snapshot.txt")


def render_help():
    os.environ["COLUMNS"] = "80"
    from tradekit.cli import build_parser
    parser = build_parser()
    sub = [a for a in parser._actions
           if isinstance(a, argparse._SubParsersAction)][0]
    parts = ["$ tradekit --help\n" + parser.format_help()]
    for name, subparser in sub.choices.items():
        parts.append(f"$ tradekit {name} --help\n"
                      + subparser.format_help())
    return "\n".join(p.rstrip() + "\n" for p in parts)


class HelpSnapshotTest(unittest.TestCase):
    def test_help_matches_snapshot(self):
        with open(SNAPSHOT, encoding="utf-8") as f:
            committed = f.read()
        self.assertEqual(
            committed, render_help(),
            "help text changed; if that is intended, regenerate with "
            "COLUMNS=80 python3 -m tests.test_help_snapshot --update")

    def test_every_command_help_names_itself(self):
        text = render_help()
        for name in ("match", "inquiry", "quote", "load", "pi", "hs",
                     "size", "query", "mcp", "agent", "dedupe",
                     "signal"):
            self.assertIn(f"$ tradekit {name} --help", text)


if __name__ == "__main__":
    if "--update" in sys.argv:
        with open(SNAPSHOT, "w", encoding="utf-8") as f:
            f.write(render_help())
        print("wrote", SNAPSHOT)
    else:
        unittest.main()
