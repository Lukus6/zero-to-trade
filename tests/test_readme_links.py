"""Relative links in the READMEs must resolve.

The README is the page sent to readers; a relative link to a moved
file is a dead evidence link. External URLs are not fetched (no
network in tests) -- only paths inside this repo, plus #anchors
against the target file's headings.
"""
import os
import re
import tempfile
import unittest
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_HEADING = re.compile(r"^#{1,6}\s+(.*)$", re.M)


def _slug(heading):
    # GitHub's heading-anchor rule, close enough for our headings:
    # lowercase, drop punctuation, spaces to hyphens.
    s = heading.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s, flags=re.UNICODE)
    return s.replace(" ", "-")


def broken_links(root, names):
    """[(file, target)] for relative links that do not resolve."""
    broken = []
    for name in names:
        path = os.path.join(root, name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for target in _LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            rel, _, anchor = target.partition("#")
            dest = (os.path.normpath(os.path.join(
                os.path.dirname(path), urllib.parse.unquote(rel)))
                if rel else path)
            if not os.path.exists(dest):
                broken.append((name, target))
                continue
            if anchor and dest.endswith(".md"):
                with open(dest, encoding="utf-8") as f:
                    slugs = {_slug(h) for h in _HEADING.findall(f.read())}
                if urllib.parse.unquote(anchor).lower() not in slugs:
                    broken.append((name, target))
    return broken


class ReadmeLinksTest(unittest.TestCase):
    def test_readme_relative_links_resolve(self):
        self.assertEqual(
            broken_links(ROOT, ["README.md", "README_zh.md"]), [])

    def test_broken_link_and_anchor_are_caught(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "a.md"), "w") as f:
                f.write("# Title\n[ok](b.md#hello-world) "
                        "[gone](nope.md) [bad anchor](b.md#nope)\n")
            with open(os.path.join(d, "b.md"), "w") as f:
                f.write("## Hello World\n")
            self.assertEqual(
                broken_links(d, ["a.md"]),
                [("a.md", "nope.md"), ("a.md", "b.md#nope")])


if __name__ == "__main__":
    unittest.main()
