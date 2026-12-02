#!/usr/bin/env python3
"""Tests for the site's generated figures (research/tools/site_figures).

A marker line `<!-- figure: <name> -->` in a rendered markdown document becomes a figure at
build time. These tests hold the three properties the mechanism promises: the marker is
replaced only where it stands alone outside a code fence, a name nobody registered stops
the build, and the same input gives byte-identical output. They also check that every
registered figure is well-formed SVG with a text alternative, and that the results figures
agree with the figures RESULTS.md states in its tables.

    python3 -m unittest tests.test_site_figures -v      (from research/)
"""
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_site        # noqa: E402
import site_figures      # noqa: E402
from site_figures import results, svg   # noqa: E402

REPO = ROOT.parent
SVG_NS = "{http://www.w3.org/2000/svg}"
TEST_NAME = "test-only-figure"


def _test_figure(ctx):
    chart = svg.hbar(ctx.name, [("alpha", 3), ("beta", 1)], title="Test bars")
    return svg.figure(ctx.name, "Test figure", chart, "A caption with `code`.")


class MarkerSubstitution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        site_figures.register(TEST_NAME)(_test_figure)

    @classmethod
    def tearDownClass(cls):
        site_figures.REGISTRY.pop(TEST_NAME, None)

    def test_marker_becomes_figure(self):
        text = f"Before.\n\n<!-- figure: {TEST_NAME} -->\n\nAfter."
        out = build_site.md_doc(text, "x.md")
        self.assertIn(f'<figure class="fig" id="fig-{TEST_NAME}">', out)
        self.assertNotIn("<!--", out)
        self.assertNotIn("&lt;!--", out)
        self.assertIn("<p>Before.</p>", out)
        self.assertIn("<p>After.</p>", out)

    def test_marker_ends_the_paragraph_above_it(self):
        out = build_site.md_doc(f"One line.\n<!-- figure: {TEST_NAME} -->", "x.md")
        self.assertLess(out.index("<p>One line.</p>"), out.index("<figure"))

    def test_marker_inside_a_fence_stays_literal(self):
        text = f"```\n<!-- figure: {TEST_NAME} -->\n```"
        out = build_site.md_doc(text, "x.md")
        self.assertNotIn("<figure", out)
        self.assertIn("&lt;!-- figure:", out)

    def test_unknown_name_fails_the_build(self):
        with self.assertRaises(site_figures.FigureError) as cm:
            build_site.md_doc("<!-- figure: no-such-figure -->", "x.md")
        self.assertIn("no-such-figure", str(cm.exception))
        self.assertIn("x.md", str(cm.exception))

    def test_malformed_marker_fails_the_build(self):
        for bad in ("<!-- figure: Bad_Name -->", "<!-- figure:  two-spaces -->",
                    "<!-- figure: unterminated"):
            with self.subTest(bad=bad), self.assertRaises(site_figures.FigureError):
                build_site.md_doc(bad, "x.md")

    def test_duplicate_registration_raises(self):
        with self.assertRaises(site_figures.FigureError):
            site_figures.register(TEST_NAME)(_test_figure)

    def test_caption_escapes_and_keeps_code(self):
        out = site_figures.render(TEST_NAME, "x.md")
        self.assertIn("<code>code</code>", out)


class EveryRegisteredFigure(unittest.TestCase):
    """Rendered twice in one process. lru_cache would hide a second computation, so the
    stats are also replayed from a cleared cache below."""

    def test_deterministic_and_well_formed(self):
        for name in sorted(site_figures.REGISTRY):
            if name == TEST_NAME:
                continue
            with self.subTest(figure=name):
                a = site_figures.render(name, "test")
                b = site_figures.render(name, "test")
                self.assertEqual(a, b)
                self.assertTrue(a.startswith('<figure class="fig"'))
                self.assertIn("<figcaption>", a)
                ET.fromstring(a)          # the whole figure is well-formed XML
                for s in re.findall(r"<svg.*?</svg>", a, re.S):
                    root = ET.fromstring(s)
                    self.assertEqual(root.get("role"), "img")
                    self.assertTrue((root.find(SVG_NS + "title").text or "").strip())
                    self.assertTrue((root.find(SVG_NS + "desc").text or "").strip())

    def test_stats_replay_is_deterministic(self):
        first = results.invocation(REPO, (28, 31))
        results.invocation.cache_clear()
        second = results.invocation(REPO, (28, 31))
        self.assertEqual(first, second)

    def test_results_page_renders_identically_twice(self):
        recs = build_site.read_records()
        a = build_site.doc_page("results", "skillbench/RESULTS.md", "t", recs)
        b = build_site.doc_page("results", "skillbench/RESULTS.md", "t", recs)
        self.assertEqual(a, b)
        self.assertGreaterEqual(a.count('<figure class="fig"'), 7)

    def test_too_long_label_raises_instead_of_clipping(self):
        with self.assertRaises(ValueError):
            svg.hbar("x", [("y" * 80, 1)], title="t")


def _md():
    return (REPO / "skillbench" / "RESULTS.md").read_text(encoding="utf-8")


def _num(cell):
    return float(re.sub(r"[^\d.+-]", "", cell))


class ResultsAgreeWithResultsMd(unittest.TestCase):
    """If RESULTS.md and a figure disagree, one of them is wrong. Fail rather than pick."""

    def test_totals(self):
        m = re.search(r"\*\*([\d,]+) runs, ([\d,]+) cases, ([\d,]+) graded assertions\*\*", _md())
        self.assertTrue(m)
        stated = tuple(int(g.replace(",", "")) for g in m.groups())
        self.assertEqual(stated, results.totals(REPO))

    def test_chat_table(self):
        rows = re.findall(r"^\| `([^`]+)` \| \*\*([+-][\d.]+) pt\*\* \| ([+-][\d.]+) pt \| "
                          r"\*\*([+-][\d.]+)\*\* \|$", _md(), re.M)
        self.assertEqual([m for m, *_ in rows], [m for _, m in results.CHAT_RUNS])
        for (rid, model), (_, om, co, did) in zip(results.CHAT_RUNS, rows):
            r = results.chat(REPO, rid, model)
            with self.subTest(model=model):
                self.assertEqual(results.pt(r["omarchy"]["lift"]), om)
                self.assertEqual(results.pt(r["control"]["lift"]), co)
                self.assertEqual(svg.fmt(r["did"] * 100, 1, True), did)

    def test_agentic_table(self):
        md = _md()
        inv = results.invocation(REPO, results.AGENTIC)
        a, b = results.AGENTIC
        om = re.search(r"^\| `omarchy-agentic-stale-advice` \| ([+-][\d.]+) pt \| ([\d.]+) \|$",
                       md, re.M)
        co = re.search(r"^\| `linux-agentic-deep-triage` \(control\) \| ([+-][\d.]+) pt \| "
                       r"([\d.]+) \|$", md, re.M)
        did = re.search(r"^\| \*\*difference in differences\*\* \| \*\*([+-][\d.]+) pt\*\* \| "
                        r"\*\*([\d.]+)\*\* \|$", md, re.M)
        self.assertEqual((results.pt(inv[a]["overall"]["lift"]), results.p2(inv[a]["overall"]["p"])),
                         om.groups())
        self.assertEqual((results.pt(inv[b]["overall"]["lift"]), results.p2(inv[b]["overall"]["p"])),
                         co.groups())
        self.assertEqual((results.pt(inv["did"]), results.p2(inv["did_p"])), did.groups())

    def test_decay_table(self):
        rows = re.findall(r"^\| (\d+) \| \**([+-][\d.]+) pt\** \| ([\d.]+) \|$", _md(), re.M)
        self.assertEqual(len(rows), len(results.DECAY))
        for pair, (n, lift, p) in zip(results.DECAY, rows):
            o = results.invocation(REPO, pair)[pair[0]]["overall"]
            with self.subTest(n=n):
                self.assertEqual(o["n_bare"] // 2, int(n))
                self.assertEqual(results.pt(o["lift"]), lift)
                self.assertEqual(results.p2(o["p"]), p)

    def test_rejection_table(self):
        rows = re.findall(r"^\| (\d+)(?: \(control\))? \| `([^`]+)` \| (\d+)/(\d+) \|$", _md(), re.M)
        self.assertTrue(rows)
        tally = {}
        for c in results._jsonl(REPO, "cases.jsonl"):
            if c["run_id"] in results.WITHDRAWN:
                k = (str(c["run_id"]), c["task_id"])
                h, n = tally.get(k, (0, 0))
                tally[k] = (h + (1 if c.get("rejections") else 0), n + 1)
        for rid, task, h, n in rows:
            self.assertEqual(tally[(rid, task)], (int(h), int(n)), f"run {rid} {task}")

    def test_tokens_sentence(self):
        m = re.search(r"([\d,]+) output tokens\s+bare against ([\d,]+) with it", _md())
        fig = site_figures.render("results-tokens", "test")
        for g in m.groups():
            self.assertIn(f">{g}<", fig)


if __name__ == "__main__":
    unittest.main()
