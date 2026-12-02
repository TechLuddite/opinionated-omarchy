"""Figures for research/README.md, which the site renders as research-readme.html.

Every number is computed at build time from research/data/problems.jsonl, read through
research/tools/corpus.py, and from research/data/categories.json and
research/validation/runs.jsonl. Nothing here is typed in from the prose.

Two numbers the README states are deliberately NOT drawn, because the corpus no longer
agrees with the prose and a figure must not contradict the page it sits on: the count of
distinct sources, and the count of records carrying `cause_reconciled`. Add them to the
tiles once the prose is brought up to date.
"""
import functools
import importlib.util
import json
from collections import Counter

from site_figures import register
from site_figures import svg
from site_figures.svg import Arrow, Box

# `corrected` is the site's blue LED. svg.BARE is the validated series colour nearest it.
CORRECTED_COLOR = svg.BARE

SEVERITY = ["critical", "high", "medium", "low"]
FREQUENCY = ["very-common", "common", "occasional", "rare"]


@functools.lru_cache(maxsize=None)
def _corpus_module(repo):
    path = repo / "research" / "tools" / "corpus.py"
    spec = importlib.util.spec_from_file_location("_site_corpus", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@functools.lru_cache(maxsize=None)
def records(repo):
    mod = _corpus_module(repo)
    return tuple(mod.read_jsonl(repo / "research" / "data" / "problems.jsonl"))


@functools.lru_cache(maxsize=None)
def categories(repo):
    with (repo / "research" / "data" / "categories.json").open(encoding="utf-8") as fh:
        return json.load(fh)


def validation_runs(repo):
    path = repo / "research" / "validation" / "runs.jsonl"
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def stats(repo):
    """Every count the corpus figures draw, as plain data, for the figures and the tests."""
    recs = records(repo)
    status = Counter(r["audit_status"] for r in recs)
    per_cat = Counter(r["category"] for r in recs)
    corrected = Counter(r["category"] for r in recs if r["audit_status"] == "corrected")
    runs = validation_runs(repo)
    return {
        "records": len(recs),
        "categories": len(per_cat),
        "status": dict(status),
        "audited": status["ok"] + status["corrected"],
        "danger": sum(1 for r in recs if (r.get("danger") or "").strip()),
        "checked_against": sum(1 for r in recs if r.get("checked_against")),
        "per_category": dict(per_cat),
        "corrected_per_category": dict(corrected),
        "severity": dict(Counter(r["severity"] for r in recs)),
        "frequency": dict(Counter(r["frequency"] for r in recs)),
        "validation_runs": len(runs),
        "validation_records": len({r["slug"] for r in runs}),
    }


def _pct(part, whole):
    return f"{part / whole * 100:.0f}%" if whole else "0%"


def check_boxes(boxes):
    """Raise if a box line would not fit at the size the site actually draws it.

    The site stylesheet sets every figure text to 12 px, which overrides the smaller
    font-size attribute svg.py gives a box's second and later lines, so measure them all
    at svg.FONT and leave 6 units each side.
    """
    for b in boxes:
        for ln in b.lines:
            if svg.text_width(ln, svg.FONT) > b.w - 12:
                raise ValueError(f"box {b.id!r} line {ln!r} does not fit at {svg.FONT} px")


_check = check_boxes


def heading(text):
    """A small heading above one panel of a figure, in the site's tile-label style."""
    return f'<div class="ft-lab" style="margin:0 0 10px">{svg.esc(text)}</div>'


def category_order(repo):
    """Category keys, most records first, ties by key so the order is fixed."""
    per = stats(repo)["per_category"]
    return sorted(per, key=lambda k: (-per[k], k))


# ---------------------------------------------------------------------------------------

@register("corpus-at-a-glance")
def fig_glance(ctx):
    s = stats(ctx.repo)
    unknown = sorted(set(s["per_category"]) - set(categories(ctx.repo)))
    if unknown:
        raise ValueError(f"records name categories missing from categories.json: {unknown}")
    tiles = svg.stat_tiles([
        ("RECORDS", s["records"], "one problem and its fix each"),
        ("CATEGORIES", s["categories"], "named in categories.json"),
        ("AUDITED", s["audited"], "records with an audit verdict"),
        ("CORRECTED", s["status"].get("corrected", 0), "an auditor rewrote part of the record"),
        ("FIX CARRIES A DANGER", s["danger"], "it can lose data or break boot"),
        ("HELD AGAINST AN INSTALL", s["checked_against"], "the record names the version"),
    ])
    unchecked = s["records"] - s["audited"]
    cap = (f"Counted from `research/data/problems.jsonl` at build time. {unchecked} records "
           f"have no audit verdict. {_pct(s['danger'], s['records'])} of records fill "
           "`danger`, and those with `checked_against` set name the Omarchy package version "
           "and date their claims were read against.")
    return svg.figure(ctx.name, "The corpus at a glance", tiles, cap)


@register("corpus-by-category")
def fig_by_category(ctx):
    s = stats(ctx.repo)
    labels = categories(ctx.repo)
    order = category_order(ctx.repo)
    per, cor = s["per_category"], s["corrected_per_category"]
    count = heading("RECORDS PER CATEGORY") + svg.hbar(f"{ctx.name}-records",
                     [(labels.get(k, k), per[k]) for k in order],
                     "Records per category")
    share = heading("SHARE CORRECTED BY THE AUDIT") + svg.hbar(f"{ctx.name}-corrected",
                     [(labels.get(k, k), cor.get(k, 0) / per[k] * 100,
                       f"{_pct(cor.get(k, 0), per[k])} {cor.get(k, 0)}/{per[k]}")
                      for k in order],
                     "Share of each category the audit corrected", max_value=100,
                     color=CORRECTED_COLOR)
    hi = max(order, key=lambda k: (cor.get(k, 0) / per[k], k))
    lo = min(order, key=lambda k: (cor.get(k, 0) / per[k], k))
    cap = (f"The first panel counts records per category. The second shows the share of each "
           f"category whose audit verdict was `corrected`, with the count. The rest are `ok`. The share runs from "
           f"{_pct(cor.get(lo, 0), per[lo])} in {labels.get(lo, lo)} to "
           f"{_pct(cor.get(hi, 0), per[hi])} in {labels.get(hi, hi)}. Both panels list the "
           "categories in the same order.")
    return svg.figure(ctx.name, "Where the records are, and how many the audit rewrote",
                      [count, share], cap)


@register("corpus-pipeline")
def fig_pipeline(ctx):
    boxes = [
        Box("harvest", 0, 0, 150, 44, ["harvest", "agents by category"]),
        Box("audit", 190, 0, 150, 44, ["audit", "a second agent"]),
        Box("merge", 190, 74, 150, 44, ["merge_gapfill.py", "applies verdicts"]),
        Box("jsonl", 95, 148, 150, 44, ["problems.jsonl", "source of truth"]),
        Box("db", 0, 228, 110, 58, ["problems.db", "build_db.py", "not tracked"]),
        Box("docs", 115, 228, 110, 58, ["docs/*.md", "build_db.py", "tracked"]),
        Box("site", 230, 228, 110, 58, ["public site", "build_site.py", "not tracked"]),
    ]
    arrows = [Arrow("harvest", "audit"), Arrow("audit", "merge"), Arrow("merge", "jsonl"),
              Arrow("jsonl", "db"), Arrow("jsonl", "docs"), Arrow("jsonl", "site")]
    _check(boxes)
    chart = svg.diagram(ctx.name, boxes, arrows,
                        "How a record reaches the corpus and the site", height=286)
    cap = ("Only `problems.jsonl` is edited. The search index, the category pages and this "
           "site are rebuilt from it and can be deleted at any time. `ingest.py` can replace "
           "the corpus from a full harvest instead of `merge_gapfill.py`, and it refuses to "
           "overwrite a non-empty corpus without `--replace`.")
    return svg.figure(ctx.name, "From harvest to page", chart, cap)


@register("corpus-severity-frequency")
def fig_severity_frequency(ctx):
    s = stats(ctx.repo)
    for field, order in (("severity", SEVERITY), ("frequency", FREQUENCY)):
        extra = sorted(set(s[field]) - set(order))
        if extra:
            raise ValueError(f"records carry {field} values the figure does not draw: {extra}")
    sev = heading("SEVERITY") + svg.hbar(f"{ctx.name}-severity",
                   [(k, s["severity"].get(k, 0)) for k in SEVERITY], "Records by severity")
    freq = heading("FREQUENCY") + svg.hbar(f"{ctx.name}-frequency",
                    [(k, s["frequency"].get(k, 0)) for k in FREQUENCY], "Records by frequency")
    cap = ("The `severity` and `frequency` each record carries, counted over all "
           f"{s['records']} records. Both are the harvester's judgement as the audit left it. "
           "Neither is measured from reports.")
    return svg.figure(ctx.name, "How bad, and how often", [sev, freq], cap)


@register("corpus-trust-signals")
def fig_trust_signals(ctx):
    s = stats(ctx.repo)
    st = s["status"]
    boxes = [
        Box("src", 0, 0, 160, 58, ["its sources", "pages it cites"]),
        Box("status", 200, 0, 140, 58, ["audit_status", f"ok {st.get('ok', 0)}",
                                        f"corrected {st.get('corrected', 0)}"]),
        Box("install", 0, 82, 160, 44, ["a real install", "Omarchy package"]),
        Box("checked", 200, 82, 140, 44, ["checked_against",
                                          f"{s['checked_against']} records"]),
        Box("vm", 0, 150, 160, 44, ["a test VM", "seed, fix, assert"]),
        Box("runs", 200, 150, 140, 44, ["validation runs",
                                        f"{s['validation_runs']} runs, "
                                        f"{s['validation_records']} record"
                                        + ("" if s["validation_records"] == 1 else "s")]),
    ]
    arrows = [Arrow("src", "status", "audit"), Arrow("install", "checked", "read"),
              Arrow("vm", "runs", "run")]
    _check(boxes)
    chart = svg.diagram(ctx.name, boxes, arrows,
                        "Three kinds of evidence, each kept in its own place", height=194)
    cap = ("Each kind of evidence is recorded separately and none updates another. "
           "`audit_status` says a record matches its cited sources. `checked_against` names the "
           "install its claims were read against. A VM run is appended to "
           "`validation/runs.jsonl` and never changes `audit_status`. Counts are from the "
           "corpus and the run log at build time.")
    return svg.figure(ctx.name, "What each provenance field means", chart, cap)
