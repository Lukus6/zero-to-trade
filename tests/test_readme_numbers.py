"""The README is the evidence page hiring readers open first.

Its test count and command list must match the code, or the first
number a reader checks is already wrong.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


class ReadmeNumbersTest(unittest.TestCase):
    def test_test_count_matches_suite(self):
        m = re.search(r"(\d+) tests, CI on Python", _readme())
        self.assertIsNotNone(m, "README test count not found")
        suite = unittest.TestLoader().discover(
            os.path.join(ROOT, "tests"), top_level_dir=ROOT)
        self.assertEqual(int(m.group(1)), suite.countTestCases())

    def test_command_list_matches_parser(self):
        from tradekit.cli import build_parser
        parser = build_parser()
        sub = [a for a in parser._actions
               if isinstance(a, __import__("argparse")._SubParsersAction)][0]
        commands = set(sub.choices)
        listed = set(re.findall(r"`([a-z]+)`", _readme().split(
            "same jobs as commands:")[1].split("\n")[0]))
        self.assertEqual(listed, commands)


if __name__ == "__main__":
    unittest.main()
