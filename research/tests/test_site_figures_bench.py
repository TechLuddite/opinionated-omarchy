#!/usr/bin/env python3
"""Tests for the skillbench page figures (research/tools/site_figures/bench.py).

Each figure must render byte-identically twice and parse as XML. The plotted values are
recomputed here by a second route and compared: bench counts from plain regexes over the
YAML and from the exported specs whose sha still matches, table values from the page lines
directly, and the MODELS.md table against the banked run it came from. Where a page states
in prose a number a figure also shows, the two must agree.

    python3 -m unittest tests.test_site_figures_bench -v      (from research/)
"""
import hashlib
import html as html_mod
import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_site        # noqa: E402
import site_figures      # noqa: E402
from site_figures import bench   # noqa: E402

REPO = ROOT.parent
BENCHES = REPO / "skillbench" / "benches"
SVG_NS = "{http://www.w3.org/2000/svg}"
PAGES = {"skillbench": "skillbench/README.md", "models": "skillbench/MODELS.md",
         "zen": "skillbench/ZEN.md"}

try:
    import yaml
except ImportError:          # the site build is stdlib only, so this check is optional
    yaml = None


def mine():
    return sorted(n for n in site_figures.REGISTRY if n.split("-")[0] in PAGES)


def desc(name):
    """The <desc> text of every SVG in a rendered figure, joined."""
    html = site_figures.render(name, "test")
    return " ".join(ET.fromstring(s).find(SVG_NS + "desc").text
                    for s in re.findall(r"<svg.*?</svg>", html, re.S))


def text(rel):
    return (REPO / rel).read_text(encoding="utf-8")


class Rendering(unittest.TestCase):
    def test_every_figure_is_deterministic_and_well_formed(self):
        names = mine()
        self.assertEqual(len(names), 17)
        for name in names:
            with self.subTest(figure=name):
                a = site_figures.render(name, "test")
                bench.benches.cache_clear()
                b = site_figures.render(name, "test")
                self.assertEqual(a, b)
                ET.fromstring(a)
                svgs = re.findall(r"<svg.*?</svg>", a, re.S)
                self.assertTrue(svgs)
                for s in svgs:
                    root = ET.fromstring(s)
                    self.assertEqual(root.get("role"), "img")
                    self.assertTrue(root.find(SVG_NS + "title").text.strip())
                    self.assertTrue(root.find(SVG_NS + "desc").text.strip())

    def test_each_figure_has_exactly_one_marker_on_its_page(self):
        for name in mine():
            page = PAGES[name.split("-")[0]]
            with self.subTest(figure=name):
                self.assertEqual(text(page).count(f"<!-- figure: {name} -->\n"), 1)

    def test_pages_render_identically_twice(self):
        recs = build_site.read_records()
        for slug, src in PAGES.items():
            with self.subTest(page=src):
                a = build_site.doc_page(slug, src, "t", recs)
                self.assertEqual(a, build_site.doc_page(slug, src, "t", recs))

    def test_captions_avoid_banned_punctuation(self):
        for name in mine():
            html = site_figures.render(name, "test")
            cap = re.search(r"<figcaption>(.*?)</figcaption>", html, re.S).group(1)
            title = re.search(r'<div class="fig-title">(.*?)</div>', html).group(1)
            for ch in ("—", "–", ";"):
                with self.subTest(figure=name, char=ch):
                    self.assertNotIn(ch, html_mod.unescape(cap + title))


class BenchReader(unittest.TestCase):
    def test_task_ids_match_a_plain_count(self):
        for p in sorted(BENCHES.glob("*.yaml")):
            raw = p.read_text(encoding="utf-8")
            ids = re.findall(r"^\s*- id:\s*(\S+)", raw, re.M)
            with self.subTest(bench=p.stem):
                self.assertEqual([t["id"] for t in bench.read_bench(p)["tasks"]], ids)

    def test_matches_every_exported_spec_with_the_same_sha(self):
        specs = REPO / "skillbench" / "results" / "specs"
        matched = 0
        for p in sorted(BENCHES.glob("*.yaml")):
            sha = hashlib.sha256(p.read_bytes()).hexdigest()[:12]
            f = specs / f"{sha}.json"
            if not f.exists():
                continue
            matched += 1
            spec = json.loads(f.read_text(encoding="utf-8"))
            got = bench.read_bench(p)
            with self.subTest(bench=p.stem):
                self.assertEqual(got["lane"], spec.get("lane") or "chat")
                self.assertEqual(got["control"], bool(spec.get("control")))
                self.assertEqual([(t["id"], t["checks"], t["post"]) for t in got["tasks"]],
                                 [(t["id"], len(t.get("checks") or []), len(t.get("post") or []))
                                  for t in spec["tasks"]])
        self.assertGreater(matched, 0, "no bench file matches an exported spec sha")

    @unittest.skipUnless(yaml, "PyYAML not installed")
    def test_matches_pyyaml_on_every_bench(self):
        for p in sorted(BENCHES.glob("*.yaml")):
            spec = yaml.safe_load(p.read_text(encoding="utf-8"))
            got = bench.read_bench(p)
            with self.subTest(bench=p.stem):
                self.assertEqual(got["name"], spec["name"])
                self.assertEqual(got["lane"], spec.get("lane") or "chat")
                self.assertEqual(got["control"], bool(spec.get("control")))
                self.assertEqual([(t["id"], t["checks"], t["post"]) for t in got["tasks"]],
                                 [(t["id"], len(t.get("checks") or []), len(t.get("post") or []))
                                  for t in spec["tasks"]])

    def test_reader_handles_indentless_lists_and_refuses_inline_ones(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.yaml"
            p.write_text("name: x\nlane: agentic\ncontrol: true\ntasks:\n- id: a\n  post:\n"
                         "  - type: file_exists\n    path: ~/a\n  - {type: file_absent, path: ~/b}\n"
                         "- id: b\n  checks: []\n", encoding="utf-8", newline="\n")
            b = bench.read_bench(p)
            self.assertEqual((b["lane"], b["control"]), ("agentic", True))
            self.assertEqual([(t["id"], t["checks"], t["post"]) for t in b["tasks"]],
                             [("a", 0, 2), ("b", 0, 0)])
            p.write_text("name: x\ntasks:\n  - id: a\n    checks: [1, 2]\n", encoding="utf-8",
                         newline="\n")
            with self.assertRaises(bench.BenchYamlError):
                bench.read_bench(p)


def _plain_suite():
    """(lane, control) counts from two regexes per file, no reader involved."""
    out = {}
    for p in BENCHES.glob("*.yaml"):
        if p.stem == "preflight-canary":         # tests the setup, measures nothing
            continue
        raw = p.read_text(encoding="utf-8")
        lane = "agentic" if re.search(r"^lane:\s*agentic\s*$", raw, re.M) else "chat"
        ctl = bool(re.search(r"^control:\s*true\s*$", raw, re.M))
        out[(lane, ctl)] = out.get((lane, ctl), 0) + 1
    return out


class SkillbenchReadme(unittest.TestCase):
    def test_suite_figure(self):
        c = _plain_suite()
        d = desc("skillbench-suite")
        for lane in ("chat", "agentic"):
            self.assertIn(f"{lane} lane: control: false {c.get((lane, False), 0)}, "
                          f"control: true {c.get((lane, True), 0)}", d)

    def test_lanes_figure(self):
        c = _plain_suite()
        d = desc("skillbench-lanes")
        self.assertIn(f"chat lane {c[('chat', False)] + c[('chat', True)]} benches", d)
        self.assertIn(f"agentic lane {c[('agentic', False)] + c[('agentic', True)]} benches", d)

    def test_assertion_bars(self):
        for name, lane, key in (("skillbench-chat-checks", "chat", "checks"),
                                ("skillbench-agentic-post", "agentic", "post")):
            d = desc(name)
            for b in bench.benches(REPO):
                if b["lane"] != lane:
                    continue
                raw = (BENCHES / f"{b['name']}.yaml").read_text(encoding="utf-8")
                n = len(re.findall(r"^\s*- id:", raw, re.M))
                total = sum(t[key] for t in b["tasks"])
                label = b["name"] + (" (control)" if b["control"] else "")
                with self.subTest(bench=b["name"]):
                    self.assertIn(f"{label}: {total} in {n} task", d)

    def test_readme_prose_agrees(self):
        md = text(PAGES["skillbench"])
        bs = bench.benches(REPO)
        controls = [b for b in bs if b["control"]]
        m = re.search(r"(\d+) specs: (\d+) Omarchy chat \+ (\d+) Omarchy agentic, (\d+) controls "
                      r"\((\d+) of them\s+agentic\)", md)
        self.assertTrue(m)
        omarchy = [b for b in bs if b["name"].startswith("omarchy-") and not b["control"]]
        self.assertEqual(tuple(int(g) for g in m.groups()), (
            len(bs), sum(b["lane"] == "chat" for b in omarchy),
            sum(b["lane"] == "agentic" for b in omarchy), len(controls),
            sum(b["lane"] == "agentic" for b in controls)))
        m = re.search(r"\*\*Control benches\.\*\* (\w+) of the (\w+)", md)
        self.assertEqual((bench.word_number(m.group(1)), bench.word_number(m.group(2))),
                         (len(controls), len(bs)))


def _results_lines():
    md = text(PAGES["models"])
    sec = md.split("## Results", 1)[1].split("\n## ", 1)[0]
    return [ln for ln in sec.split("\n") if ln.startswith("| `")]


class ModelsPage(unittest.TestCase):
    def test_table_parse_finds_every_row(self):
        lines = _results_lines()
        rows = bench.model_rows(REPO)
        self.assertEqual(len(rows), len(lines))
        self.assertEqual([r["model"] for r in rows],
                         [re.match(r"\| `([^`]+)`", ln).group(1) for ln in lines])

    def test_matrix_shows_every_row(self):
        d = desc("models-gate-matrix")
        for ln in _results_lines():
            cells = [c.strip().replace("`", "").replace("*", "") for c in ln.strip("|").split("|")]
            with self.subTest(model=cells[0]):
                self.assertIn(f"{cells[0]}: tools {'no' if 'no tools' in cells[6] else 'yes'}, "
                              f"on GPU {cells[3]}, score {cells[4]}, time {cells[5]}", d)

    def test_funnel_and_prose_agree(self):
        cells = [[c.strip() for c in ln.strip("|").split("|")] for ln in _results_lines()]
        tools = [c for c in cells if "no tools" not in c[6]]
        gpu = [c for c in tools if c[3] == "100%"]
        capable = [c for c in gpu if c[4].strip("*") == "8/8" and "capable" in c[6]]
        d = desc("models-gate-funnel")
        for label, n in (("models in the table", len(cells)),
                         ("gate 1: declare tool support", len(tools)),
                         ("gate 2: also fit on the GPU", len(gpu)),
                         ("and scored full marks", len(capable))):
            self.assertIn(f"{label}: {n}.", d + ".")
        md = text(PAGES["models"])
        m = re.search(r"\*\*(\w+) of (\w+) local models can run this bench at all\*\*", md)
        self.assertEqual((bench.word_number(m.group(1)), bench.word_number(m.group(2))),
                         (len(capable), len(tools)))
        self.assertIn(f"all {len(tools)} tool-capable models", md)

    def test_root_config_assertion_count(self):
        md = text(PAGES["models"])
        m = re.search(r"`omarchy-agentic-root-config` has (\d+) post assertions", md)
        b = bench.read_bench(BENCHES / "omarchy-agentic-root-config.yaml")
        self.assertEqual(int(m.group(1)), bench.assertions(b))

    def test_table_scores_come_from_banked_runs(self):
        """Each score and time is one banked case of run 21 or run 22. Run 21 scored qwen3.8:27b
        5/8 with an error, and the table shows its run 22 re-run, which the row says."""
        cases = {}
        with (REPO / "skillbench" / "results" / "cases.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                c = json.loads(line)
                if c["run_id"] in (21, 22):
                    cases.setdefault(c["model"], []).append(
                        (c["run_id"], f"{c['n_post_passed']}/{c['n_post']}",
                         f"{round(c['latency_s'])} s"))
        for r in bench.model_rows(REPO):
            if r["score"] == "n/a":
                self.assertNotIn(r["model"], cases)
                continue
            with self.subTest(model=r["model"]):
                hits = [rid for rid, s, t in cases[r["model"]]
                        if (s, t) == (r["score"], r["time"])]
                self.assertTrue(hits)
                if "run 22" not in r["what happened"]:
                    self.assertEqual(hits, [21])


def _typed_cases():
    """Typed cases straight from the export, with no reader from bench.py involved."""
    res = REPO / "skillbench" / "results"
    with (res / "runs.jsonl").open(encoding="utf-8") as fh:
        runs = {r["id"]: r for r in map(json.loads, fh)
                if (r.get("params") or {}).get("input") == "typed"}
    with (res / "cases.jsonl").open(encoding="utf-8") as fh:
        cases = [c for c in map(json.loads, fh) if c["run_id"] in runs]
    return runs, cases


class TypedLane(unittest.TestCase):
    def test_cases_per_bench(self):
        runs, cases = _typed_cases()
        per = {}
        for c in cases:
            key = (runs[c["run_id"]]["bench"], c["variant"])
            per[key] = per.get(key, 0) + 1
        d = desc("skillbench-typed-cases")
        for b in {k[0] for k in per}:
            with self.subTest(bench=b):
                self.assertIn(f"{b}: none {per.get((b, 'none'), 0)}, "
                              f"stock {per.get((b, 'stock'), 0)}", d)

    def test_cases_per_model_and_how_they_ended(self):
        runs, cases = _typed_cases()
        per = {}
        for c in cases:
            e = (c["error"] or "").lower()
            kind = ("finished" if c["status"] == "ok" else
                    "ended by the runner" if re.search(r"exceeded|stalled", e) else
                    "harness or server error" if "ended the turn with an error" in e else
                    "setup error")
            m = per.setdefault(c["model"], {"runs": set()})
            m["runs"].add(c["run_id"])
            m[kind] = m.get(kind, 0) + 1
        d = desc("models-typed-cases")
        for model, m in per.items():
            lo, hi = min(m["runs"]), max(m["runs"])
            span = f"run {lo}" if lo == hi else f"runs {lo} to {hi}"
            counts = [m.get(k, 0) for k in bench.OUTCOMES]
            with self.subTest(model=model):
                self.assertIn(f"{model}, {span}: {sum(counts)} cases, " + ", ".join(
                    f"{n} {k}" for n, k in zip(counts, bench.OUTCOMES)), d)

    def test_card_figure_shows_every_table_row(self):
        md = text(PAGES["models"])
        sec = md.split("## The models the typed lane runs", 1)[1].split("\n## ", 1)[0]
        lines = [ln for ln in sec.split("\n") if re.match(r"^\| [A-Za-z]", ln)][1:]
        self.assertTrue(lines)
        d = desc("models-typed-card")
        for ln in lines:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            with self.subTest(model=cells[0]):
                self.assertIn(f"{cells[0]}: {cells[4].split()[0]} of 24 GiB", d)


class ZenPage(unittest.TestCase):
    def test_reachability(self):
        md = text(PAGES["zen"])
        line = re.search(r"^listed (\d+) \| probed (\d+) \| reachable (\d+) \| HTTP 500 on (\d+)$",
                         md, re.M)
        listed, probed, reach, h500 = (int(g) for g in line.groups())
        e = re.search(r"^(\w+) of the (\w+) returned `null`", md, re.M)
        empty, of = bench.word_number(e.group(1)), bench.word_number(e.group(2))
        self.assertEqual(of, reach)
        d = desc("zen-reachability")
        for label, n in (("listed by GET /models", listed), ("probed", probed),
                         ("bare HTTP 500", h500), ("reachable", reach),
                         ("reachable, content empty", empty)):
            self.assertIn(f"{label}: {n}.", d + ".")
        m = re.search(r"on (\d+) of (\d+) models", md)       # section 4
        self.assertEqual((int(m.group(1)), int(m.group(2))), (h500, probed))

    def test_options_table(self):
        md = text(PAGES["zen"])
        d = desc("zen-options-ignored")
        self.assertIn("asked for, options.num_predict: 8.", d)
        for server, n in re.findall(r"^\| (Ollama|Zen) `/v1` \| (\d+) \|$", md, re.M):
            self.assertIn(f"returned by {server} /v1: {n}.", d + ".")

    def test_case_tokens_match_the_page_and_estimate_cost(self):
        md = text(PAGES["zen"])
        rows = dict((v, (int(i.replace(",", "")), int(o.replace(",", ""))))
                    for v, i, o in re.findall(r"^\| `([a-z:]+)` \| ([\d,]+) \| ([\d,]+) \|$",
                                              md, re.M))
        tool = text("skillbench/tools/estimate_cost.py")
        for v, (i, o) in rows.items():
            with self.subTest(variant=v):
                self.assertRegex(tool, rf'"{re.escape(v)}":\s*\{{"in": {i},\s*"out": {o}\}}')
        d = desc("zen-case-tokens")
        b, s = rows["none"], rows["skill:omarchy"]
        self.assertIn(f"input tokens per case: none {b[0]:,}, skill:omarchy {s[0]:,}", d)
        self.assertIn(f"output tokens per case: none {b[1]:,}, skill:omarchy {s[1]:,}", d)

    def test_cost_table(self):
        md = text(PAGES["zen"])
        sec = md.split("| scope | cost |", 1)[1].split("\n\n", 1)[0]
        rows = re.findall(r"^\| (.+?) \| (\$[\d.,]+) \|$", sec, re.M)
        self.assertEqual(len(rows), 5)
        d = desc("zen-run-cost")
        for scope, cost in rows:
            self.assertIn(f"{scope.replace('`', '')}: {cost}", d)

    def test_request_path_numbers_each_section_once(self):
        md = text(PAGES["zen"])
        sections = re.findall(r"^### (\d)\. ", md, re.M)
        self.assertEqual(sections, ["1", "2", "3", "4", "5", "6"])
        html = site_figures.render("zen-request-path", "test")
        badges = re.findall(r'<text [^>]*text-anchor="middle" style="font-size:10.5px">(\d)</text>', html)
        self.assertEqual(sorted(badges), sections)


if __name__ == "__main__":
    unittest.main()
