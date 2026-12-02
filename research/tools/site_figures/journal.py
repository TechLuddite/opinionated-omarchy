"""Figures for JOURNAL.md, which the site renders as journal.html.

Both figures are parsed from the journal itself at build time, so they move when the
journal does. A heading or passage that no longer parses raises, rather than drawing a
figure from stale assumptions.

journal-sessions   one column per week, counting `## Session of YYYY-MM-DD...` headings.
                   A heading that spans two days counts once, at its first date.
journal-o3         the O3 re-audit outcome, parsed from the one passage in the START HERE
                   block that states it per category.
"""
import datetime as dt
import re

from site_figures import register
from site_figures import svg

SESSION = re.compile(r"^## Session of (\d{4}-\d{2}-\d{2})", re.M)
SESSION_ANY = re.compile(r"^## Session of", re.M)
O3 = re.compile(r"\*\*O3 IS COMPLETE: (\d+) records\s+(?:>\s*)?have been re-audited that way and "
                r"(\d+) of them needed correcting\*\*, across (.*?)\. That is", re.S)
O3_ITEM = re.compile(r"`([a-z0-9-]+)` \((\d+)\)")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _text(repo):
    return (repo / "JOURNAL.md").read_text(encoding="utf-8")


def session_dates(repo):
    text = _text(repo)
    dates = [dt.date.fromisoformat(d) for d in SESSION.findall(text)]
    if len(dates) != len(SESSION_ANY.findall(text)):
        raise ValueError("JOURNAL.md has a '## Session of' heading without a YYYY-MM-DD date")
    if not dates:
        raise ValueError("JOURNAL.md has no '## Session of YYYY-MM-DD' headings")
    return sorted(dates)


def sessions_per_week(repo):
    """[(monday, count)] for every week from the first session to the last, zeros kept."""
    dates = session_dates(repo)
    monday = dates[0] - dt.timedelta(days=dates[0].weekday())
    last = dates[-1] - dt.timedelta(days=dates[-1].weekday())
    weeks = []
    while monday <= last:
        end = monday + dt.timedelta(days=7)
        weeks.append((monday, sum(1 for d in dates if monday <= d < end)))
        monday = end
    return weeks


def o3(repo):
    """(re-audited, corrected, [(category, count), ...]) from the START HERE passage."""
    m = O3.search(_text(repo))
    if not m:
        raise ValueError("JOURNAL.md no longer carries the 'O3 IS COMPLETE: N records have "
                         "been re-audited that way and M of them needed correcting' passage")
    total, corrected = int(m.group(1)), int(m.group(2))
    items = [(c, int(n)) for c, n in O3_ITEM.findall(m.group(3))]
    if sum(n for _, n in items) != total:
        raise ValueError(f"JOURNAL.md's O3 passage lists {sum(n for _, n in items)} records "
                         f"per category but states {total}")
    return total, corrected, items


@register("journal-sessions")
def fig_sessions(ctx):
    weeks = sessions_per_week(ctx.repo)
    cols, seen = [], set()
    for monday, n in weeks:
        # Name a week by its month when it is the first week starting in that month.
        key = (monday.year, monday.month)
        label = "" if key in seen else MONTHS[monday.month - 1]
        seen.add(key)
        cols.append((label, n, None, f"week of {monday.isoformat()}"))
    chart = svg.columns(ctx.name, cols, "Journal sessions per week")
    dates = session_dates(ctx.repo)
    busiest = max(weeks, key=lambda w: (w[1], -w[0].toordinal()))
    idle = sum(1 for _, n in weeks if n == 0)
    cap = (f"{len(dates)} sessions from {dates[0].isoformat()} to {dates[-1].isoformat()}, "
           f"counted from the session headings below. Each column is one week from Monday. A "
           "month name marks the first week that starts in that month. The busiest week, from "
           f"{busiest[0].isoformat()}, held {busiest[1]} sessions, and {idle} of the "
           f"{len(weeks)} weeks held none.")
    return svg.figure(ctx.name, "When the work happened", chart, cap)


@register("journal-o3")
def fig_o3(ctx):
    total, corrected, items = o3(ctx.repo)
    order = sorted(items, key=lambda kv: (-kv[1], kv[0]))
    tiles = svg.stat_tiles([
        ("RE-AUDITED", total, "held against what Omarchy 4 ships"),
        ("NEEDED CORRECTING", corrected, f"{corrected / total * 100:.0f}% of them"),
        ("NOT CORRECTED", total - corrected, "confirmed as they stood"),
    ])
    chart = svg.hbar(ctx.name, order, "O3 re-audit, records per category")
    cap = ("Parsed from the O3 paragraph in the START HERE block below, item 2. O3 re-audited "
           "every `ok` record carrying a `danger` that applies to Omarchy. The journal states "
           "the corrected count only for the whole pass, so the bars show how many records "
           "each category contributed.")
    return svg.figure(ctx.name, "The O3 re-audit", [tiles, chart], cap)
