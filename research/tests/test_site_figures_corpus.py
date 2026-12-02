#!/usr/bin/env python3
"""Tests for the corpus, journal and writeup figures (site_figures/corpus.py, journal.py,
writeups.py) and the columns() primitive.

Each figure must render byte-identically twice and parse as XML. The plotted values are
checked against a recomputation that does not use the figure modules: the corpus is read
with plain json, the journal headings with their own regex, and the printed text inside
each SVG is compared with what that recomputation says it should be.

    python3 -m unittest tests.test_site_figures_corpus -v      (from research/)
"""
import datetime as dt
import html as htmllib
import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_site        # noqa: E402
import site_figures      # noqa: E402
from site_figures import corpus, journal, svg   # noqa: E402

REPO = ROOT.parent
SVG_NS = "{http://www.w3.org/2000/svg}"
MINE = ["corpus-at-a-glance", "corpus-by-category", "corpus-pipeline",
        "corpus-severity-frequency", "corpus-trust-signals", "journal-sessions",
        "journal-o3", "writeups-defect-path"]
PAGES = {"research-readme": "research/README.md", "journal": "JOURNAL.md",
         "writeups": "writeups/2026-09-01-merge-gapfill-silent-defects.md"}


def _raw_records():
    with (ROOT / "data" / "problems.jsonl").open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _labels():
    with (ROOT / "data" / "categories.json").open(encoding="utf-8") as fh:
        return json.load(fh)


def _svg_texts(html, svg_id=None):
    """The <text> contents of every SVG in a figure, or of the one with that title id."""
    out = []
    for s in re.findall(r"<svg.*?</svg>", html, re.S):
        root = ET.fromstring(s)
        if svg_id and root.find(SVG_NS + "title").get("id") != f"{svg_id}-t":
            continue
        out.append([t.text for t in root.iter(SVG_NS + "text")])
    return out


def _tiles(html):
    return dict(zip(re.findall(r'<div class="ft-lab">([^<]*)</div>', html),
                    [v.replace(",", "") for v in
                     re.findall(r'<div class="ft-val">([^<]*)</div>', html)]))


class Rendering(unittest.TestCase):
    def test_registered(self):
        for name in MINE:
            self.assertIn(name, site_figures.REGISTRY)

    def test_deterministic_and_well_formed(self):
        for name in MINE:
            with self.subTest(figure=name):
                a = site_figures.render(name, "test")
                corpus.records.cache_clear()
                corpus.categories.cache_clear()
                b = site_figures.render(name, "test")
                self.assertEqual(a, b)
                ET.fromstring(a)
                for s in re.findall(r"<svg.*?</svg>", a, re.S):
                    root = ET.fromstring(s)
                    self.assertEqual(root.get("role"), "img")
                    self.assertTrue((root.find(SVG_NS + "desc").text or "").strip())

    def test_markers_present_and_pages_render(self):
        recs = build_site.read_records()
        for slug, src in PAGES.items():
            text = (REPO / src).read_text(encoding="utf-8")
            names = re.findall(r"^<!-- figure: ([a-z0-9-]+) -->$", text, re.M)
            with self.subTest(page=src):
                self.assertTrue(names)
                for n in names:
                    self.assertIn(n, MINE)
                page = build_site.doc_page(slug, src, "t", recs)
                self.assertEqual(page.count('<figure class="fig"'), len(names))

    def test_journal_markers_sit_above_line_135(self):
        lines = (REPO / "JOURNAL.md").read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines, 1):
            if line.startswith("<!-- figure:"):
                self.assertLess(i, 135, line)

    def test_captions_avoid_banned_punctuation(self):
        for name in MINE:
            html = site_figures.render(name, "test")
            prose = htmllib.unescape(re.sub(r"<code>.*?</code>", "", re.search(
                r"<figcaption>(.*?)</figcaption>", html, re.S).group(1)))
            with self.subTest(figure=name):
                self.assertNotRegex(prose, "[\u2014\u2013;]")
                self.assertNotIn(" - ", prose)


class CorpusValues(unittest.TestCase):
    def setUp(self):
        self.recs = _raw_records()

    def test_tiles(self):
        tiles = _tiles(site_figures.render("corpus-at-a-glance", "test"))
        st = Counter(r["audit_status"] for r in self.recs)
        self.assertEqual(tiles["RECORDS"], str(len(self.recs)))
        self.assertEqual(tiles["CATEGORIES"], str(len({r["category"] for r in self.recs})))
        self.assertEqual(tiles["AUDITED"], str(st["ok"] + st["corrected"]))
        self.assertEqual(tiles["CORRECTED"], str(st["corrected"]))
        self.assertEqual(tiles["FIX CARRIES A DANGER"],
                         str(sum(1 for r in self.recs if (r["danger"] or "").strip())))
        self.assertEqual(tiles["HELD AGAINST AN INSTALL"],
                         str(sum(1 for r in self.recs if r.get("checked_against"))))

    def test_tiles_agree_with_readme_prose(self):
        md = (ROOT / "README.md").read_text(encoding="utf-8")
        m = re.search(r"\*\*([\d,]+) problems across (\d+) categories\*\*", md)
        tiles = _tiles(site_figures.render("corpus-at-a-glance", "test"))
        self.assertEqual(m.group(1).replace(",", ""), tiles["RECORDS"])
        self.assertEqual(m.group(2), tiles["CATEGORIES"])
        table = dict(re.findall(r"^\| `(ok|corrected)` \| (\d+) \|", md, re.M))
        self.assertEqual(table["corrected"], tiles["CORRECTED"])
        self.assertEqual(int(table["ok"]) + int(table["corrected"]), int(tiles["AUDITED"]))

    def test_by_category(self):
        html = site_figures.render("corpus-by-category", "test")
        labels = _labels()
        per = Counter(r["category"] for r in self.recs)
        cor = Counter(r["category"] for r in self.recs if r["audit_status"] == "corrected")
        order = sorted(per, key=lambda k: (-per[k], k))
        want_counts = []
        want_share = []
        for k in order:
            want_counts += [labels[k], str(per[k])]
            want_share += [labels[k], f"{cor[k] / per[k] * 100:.0f}% {cor[k]}/{per[k]}"]
        self.assertEqual(_svg_texts(html, "corpus-by-category-records")[0], want_counts)
        self.assertEqual(_svg_texts(html, "corpus-by-category-corrected")[0], want_share)
        self.assertEqual(sum(per.values()), len(self.recs))

    def test_severity_frequency(self):
        html = site_figures.render("corpus-severity-frequency", "test")
        for field, order in (("severity", ["critical", "high", "medium", "low"]),
                             ("frequency", ["very-common", "common", "occasional", "rare"])):
            c = Counter(r[field] for r in self.recs)
            self.assertEqual(set(c), set(order))
            want = [x for k in order for x in (k, str(c[k]))]
            self.assertEqual(_svg_texts(html, f"corpus-severity-frequency-{field}")[0], want)

    def test_trust_signals(self):
        texts = _svg_texts(site_figures.render("corpus-trust-signals", "test"))[0]
        st = Counter(r["audit_status"] for r in self.recs)
        self.assertIn(f"ok {st['ok']}", texts)
        self.assertIn(f"corrected {st['corrected']}", texts)
        self.assertIn(f"{sum(1 for r in self.recs if r.get('checked_against'))} records", texts)
        with (ROOT / "validation" / "runs.jsonl").open(encoding="utf-8") as fh:
            runs = [json.loads(line) for line in fh if line.strip()]
        n = len({r["slug"] for r in runs})
        self.assertIn(f"{len(runs)} runs, {n} record{'' if n == 1 else 's'}", texts)


class JournalValues(unittest.TestCase):
    def setUp(self):
        self.text = (REPO / "JOURNAL.md").read_text(encoding="utf-8")

    def test_sessions_per_week(self):
        heads = re.findall(r"^## Session of (\d{4})-(\d\d)-(\d\d)", self.text, re.M)
        self.assertEqual(len(heads), len(re.findall(r"^## Session of", self.text, re.M)))
        dates = sorted(dt.date(int(y), int(m), int(d)) for y, m, d in heads)
        weeks = Counter(d.isocalendar()[:2] for d in dates)
        first = dates[0] - dt.timedelta(days=dates[0].weekday())
        want, monday = [], first
        while monday <= dates[-1]:
            want.append(weeks.get(monday.isocalendar()[:2], 0))
            monday += dt.timedelta(days=7)
        got = [n for _, n in journal.sessions_per_week(REPO)]
        self.assertEqual(got, want)
        self.assertEqual(sum(got), len(dates))
        html = site_figures.render("journal-sessions", "test")
        printed = [t for t in _svg_texts(html)[0] if t.isdigit()]
        self.assertEqual(printed, [str(n) for n in want])
        self.assertIn(f"{len(dates)} sessions from {dates[0].isoformat()}", html)

    def test_o3_passage(self):
        para = re.search(r"\*\*O3 IS COMPLETE:(.*?)That is every", self.text, re.S).group(1)
        flat = re.sub(r"\s*>\s*", " ", para)
        total, corrected = map(int, re.search(
            r"(\d+) records have been re-audited that way and (\d+) of them", flat).groups())
        items = [(c, int(n)) for c, n in re.findall(r"`([a-z0-9-]+)` \((\d+)\)", flat)]
        self.assertEqual(journal.o3(REPO), (total, corrected, items))
        self.assertEqual(sum(n for _, n in items), total)
        html = site_figures.render("journal-o3", "test")
        tiles = _tiles(html)
        self.assertEqual(tiles["RE-AUDITED"], str(total))
        self.assertEqual(tiles["NEEDED CORRECTING"], str(corrected))
        self.assertEqual(tiles["NOT CORRECTED"], str(total - corrected))
        order = sorted(items, key=lambda kv: (-kv[1], kv[0]))
        self.assertEqual(_svg_texts(html)[0], [x for c, n in order for x in (c, str(n))])

    def test_o3_agrees_with_readme(self):
        md = (ROOT / "README.md").read_text(encoding="utf-8")
        m = re.search(r"\*\*(\d+) records have since been\s+checked against what Omarchy 4 "
                      r"actually ships, and (\d+) of them needed correcting\*\*", md)
        total, corrected, _ = journal.o3(REPO)
        self.assertEqual((int(m.group(1)), int(m.group(2))), (total, corrected))


class ColumnsPrimitive(unittest.TestCase):
    def test_values_and_labels(self):
        s = svg.columns("c", [("Jan", 3), ("", 0, None, "week 2"), ("", 5)], title="T")
        root = ET.fromstring(s)
        texts = [t.text for t in root.iter(SVG_NS + "text")]
        self.assertEqual(texts, ["3", "Jan", "0", "5"])
        self.assertIn("week 2: 0", root.find(SVG_NS + "desc").text)

    def test_overlapping_labels_raise(self):
        with self.assertRaises(ValueError):
            svg.columns("c", [("September", 1), ("October", 2)], title="T", width=60)


if __name__ == "__main__":
    unittest.main()
