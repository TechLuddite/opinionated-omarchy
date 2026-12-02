"""SVG and HTML primitives for site figures. Stdlib only, no JavaScript, no external fetch.

Every primitive returns a string. Charts return one <svg> element with role="img", a
<title> and a <desc>. The <desc> is generated from the data, so the text alternative
always lists every plotted value. Every value is also printed on the chart, because the
site has no hover layer. Wrap one or more of them in figure() to get the <figure> with
its title and caption.

LAYOUT. Charts are drawn in a narrow coordinate space, W = 340 units wide by default.
CSS scales them to the column width, capped at 1.35 times their drawn width, so text
stays near body size on a desktop and above 10 px on a 400 px phone. Labels sit ABOVE
their marks rather than in a left gutter, which is what makes the narrow width work. A
label or value that would not fit raises ValueError instead of being clipped, so measure
by shortening the text.

COLOUR. Text never takes a series colour. Theme colours come from the site's CSS
variables through classes (see the .fig rules in build_site.py STYLE). Series colours are
the constants below. Both pairs pass the dataviz validator on the figure surface #0c1119
(lightness band, chroma floor, colour-vision separation, contrast). Blue and violet are
too close to each other to share a chart, so a chart uses BARE with SKILL, or OMARCHY with
CONTROL. They are the site's own accent hues stepped into the validator's band.

    BARE    #5f86e0   a run without the skill
    SKILL   #2db59b   the same run with the skill
    OMARCHY #a682e6   Omarchy tasks or benches
    CONTROL #c8902e   general-Linux control tasks or benches
    NEUTRAL #61707f   a single series, where colour carries no identity

PRIMITIVES, one example each.

hbar(name, rows, title=..., max_value=None, fmt=None, color=NEUTRAL)
    One horizontal bar per row. A row is (label, value), (label, value, text) or
    (label, value, text, color). `text` replaces the printed value.

        hbar("x", [("bare", 3257), ("skill", 1000)], title="Output tokens",
             fmt=lambda v: f"{v:,.0f}")

paired_bars(name, groups, series, title=..., max_value=1.0, fmt=None, heading=None)
    Several bars per group, one per series, with a legend. A group is
    (label, [value, ...]) or (label, [value, ...], [text, ...]). `series` is a list of
    (label, color) in the same order as the values.

        paired_bars("x", [("qwen3.6-plus", [0.70, 0.93])],
                    [("bare", BARE), ("skill", SKILL)], title="Mean score",
                    fmt=lambda v: f"{v*100:.1f}%")

dot_interval(name, groups, title=..., domain=(lo, hi), ticks=[...], series=None,
             axis_label="", zero=0)
    A dot per row with an optional interval line, on one shared axis with a reference
    line at `zero`. A group is (label, note, [Point, ...]). The label and the note share
    a header line, left and right. A Point carries its own short gutter label, value,
    interval, colour and printed text.

        dot_interval("x", [("deepseek-v4-flash", "DiD +23.2", [
                        Point("Omarchy", 25.1, 17.4, 32.8, OMARCHY, "+25.1"),
                        Point("control", 1.8, -4.2, 7.9, CONTROL, "+1.8")])],
                     title="Lift", domain=(-20, 40), ticks=[-20, 0, 20, 40],
                     series=[("Omarchy tasks", OMARCHY), ("control tasks", CONTROL)],
                     axis_label="lift, percentage points")

stat_tiles(tiles)
    A row of big numbers as HTML, which wraps on a phone. A tile is (label, value) or
    (label, value, note). Numbers are formatted with thousands separators.

        stat_tiles([("runs", 46), ("cases", 3746, "every case in the export")])

diagram(name, boxes, arrows, title=..., width=W, height=...)
    Boxes and straight arrows. A Box has an id, a position, a size and text lines, and
    an optional accent colour for its border. An Arrow joins two box ids, leaving and
    entering by the facing edges, with an optional label at its midpoint.

        diagram("x", [Box("jsonl", 0, 0, 140, 44, ["problems.jsonl", "source of truth"]),
                      Box("db", 200, 0, 140, 44, ["problems.db", "derived"])],
                [Arrow("jsonl", "db", "build_db.py")], title="Corpus build", height=60)

figure(name, title, bodies, caption)
    The wrapper every registered figure returns. `bodies` is one string or a list of
    them, stacked. In `caption`, backticks become <code>, as in the markdown around it.

Helpers: fmt(x, digits=1, sign=False) formats a number deterministically and never
prints "-0.0". esc() is html.escape with quotes.
"""
import html
from dataclasses import dataclass

W = 340
FONT = 12          # labels and values, in user units
SMALL = 10.5       # axis ticks, legend, gutter labels
CHAR = 0.62        # advance of the monospace stack, in em, slightly generous
BAR = 12           # bar thickness, under the 24 px cap
SCALE_CAP = 1.35   # how far CSS may enlarge a chart beyond its drawn width

BARE = "#5f86e0"
SKILL = "#2db59b"
OMARCHY = "#a682e6"
CONTROL = "#c8902e"
NEUTRAL = "#61707f"


def esc(s):
    return html.escape(str(s), quote=True)


def fmt(x, digits=1, sign=False):
    s = f"{x:+.{digits}f}" if sign else f"{x:.{digits}f}"
    if float(s) == 0:
        s = s.lstrip("+-")
        if sign:
            s = "+" + s
    return s


def _n(x):
    """A coordinate, at one decimal, without a trailing .0."""
    s = f"{x:.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    return "0" if s == "-0" else s


def text_width(s, size=FONT):
    return len(str(s)) * size * CHAR


def _fits(s, size, room, what):
    if text_width(s, size) > room + 1e-9:
        raise ValueError(f"{what} {s!r} is about {text_width(s, size):.0f} units wide and "
                         f"has {room:.0f}. Shorten it or widen the chart.")


def _text(x, y, s, cls, anchor="start", size=None):
    a = "" if anchor == "start" else f' text-anchor="{anchor}"'
    sz = f' style="font-size:{_n(size)}px"' if size else ""   # inline: the site stylesheet sets 12px on every figure text
    return f'<text x="{_n(x)}" y="{_n(y)}" class="{cls}"{a}{sz}>{esc(s)}</text>'


def _svg(name, width, height, title, desc, body):
    return (f'<svg class="fig-svg" xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 {_n(width)} {_n(height)}" width="{_n(width)}" height="{_n(height)}" '
            f'style="max-width:{_n(width * SCALE_CAP)}px" role="img" '
            f'aria-labelledby="{esc(name)}-t {esc(name)}-d">'
            f'<title id="{esc(name)}-t">{esc(title)}</title>'
            f'<desc id="{esc(name)}-d">{esc(desc)}</desc>{body}</svg>')


def _bar_path(x0, y, length, h, color):
    """A horizontal bar: square at the baseline, 4 px rounded data end."""
    if length <= 0:
        return ""
    r = min(4.0, length, h / 2)
    x1 = x0 + length
    d = (f"M{_n(x0)} {_n(y)}H{_n(x1 - r)}A{_n(r)} {_n(r)} 0 0 1 {_n(x1)} {_n(y + r)}"
         f"V{_n(y + h - r)}A{_n(r)} {_n(r)} 0 0 1 {_n(x1 - r)} {_n(y + h)}H{_n(x0)}Z")
    return f'<path d="{d}" fill="{color}"/>'


def _legend(series, y, width):
    """Swatch and label pairs on one line. Returns (svg, height used)."""
    out, x = [], 0.0
    for label, color in series:
        need = 14 + text_width(label, SMALL) + 16
        if x + need > width + 16:
            raise ValueError(f"legend does not fit in {width} units")
        out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="10" height="10" rx="2" fill="{color}"/>')
        out.append(_text(x + 14, y + 9, label, "fig-leg", size=SMALL))
        x += need
    return "".join(out), 20


def _heading(s, y, width):
    _fits(s, FONT, width, "heading")
    return _text(0, y + FONT, s, "fig-head"), FONT + 8


def _default_fmt(v):
    return fmt(v, 1) if isinstance(v, float) else f"{v:,}"


def hbar(name, rows, title, max_value=None, fmt=None, color=NEUTRAL, width=W):
    fmt = fmt or _default_fmt
    norm = []
    for r in rows:
        label, value = r[0], r[1]
        text = r[2] if len(r) > 2 and r[2] is not None else fmt(value)
        norm.append((label, value, text, r[3] if len(r) > 3 else color))
    top = max_value if max_value is not None else max((v for _, v, _, _ in norm), default=1) or 1
    room = max(text_width(t) for _, _, t, _ in norm) + 8
    span = width - room
    body, y = [], 0.0
    for label, value, text, c in norm:
        _fits(label, FONT, width, "label")
        body.append(_text(0, y + FONT, label, "fig-lab"))
        by = y + FONT + 5
        length = span * max(value, 0) / top
        body.append(_bar_path(0, by, length, BAR, c))
        body.append(_text(length + 6, by + BAR - 2, text, "fig-val"))
        y = by + BAR + 12
    height = y - 6
    body.insert(0, f'<line x1="0.5" y1="{_n(FONT + 3)}" x2="0.5" y2="{_n(height)}" class="fig-axis"/>')
    desc = title + ". " + ". ".join(f"{l}: {t}" for l, _, t, _ in norm) + "."
    return _svg(name, width, height, title, desc, "".join(body))


def paired_bars(name, groups, series, title, max_value=1.0, fmt=None, heading=None, width=W):
    fmt = fmt or _default_fmt
    body, y = [], 0.0
    if heading:
        h, dy = _heading(heading, y, width)
        body.append(h)
        y += dy
    leg, dy = _legend(series, y, width)
    body.append(leg)
    y += dy + 4
    texts_all = []
    for g in groups:
        label, values = g[0], g[1]
        texts = g[2] if len(g) > 2 else [fmt(v) for v in values]
        if len(values) != len(series) or len(texts) != len(series):
            raise ValueError(f"group {label!r} has {len(values)} values for {len(series)} series")
        texts_all.append((label, values, texts))
    room = max(text_width(t) for _, _, ts in texts_all for t in ts) + 8
    span = width - room
    desc_parts = []
    first_bar = None
    for label, values, texts in texts_all:
        _fits(label, FONT, width, "group label")
        body.append(_text(0, y + FONT, label, "fig-lab"))
        by = y + FONT + 5
        first_bar = by if first_bar is None else first_bar
        for (slabel, color), v, t in zip(series, values, texts):
            length = span * max(v, 0) / max_value
            body.append(_bar_path(0, by, length, BAR, color))
            body.append(_text(length + 6, by + BAR - 2, t, "fig-val"))
            by += BAR + 2
        desc_parts.append(f"{label}: " + ", ".join(
            f"{s} {t}" for (s, _), t in zip(series, texts)))
        y = by + 10
    height = y - 4
    body.insert(0, f'<line x1="0.5" y1="{_n(first_bar - 2)}" x2="0.5" y2="{_n(height)}" class="fig-axis"/>')
    desc = (f"{heading}. " if heading else "") + title + ". " + ". ".join(desc_parts) + "."
    return _svg(name, width, height, title, desc, "".join(body))


@dataclass(frozen=True)
class Point:
    label: str              # short gutter label, may be ""
    value: float
    lo: float = None        # interval, optional
    hi: float = None
    color: str = NEUTRAL
    text: str = ""          # printed in the right column, the value if empty


def dot_interval(name, groups, title, domain, ticks, series=None, axis_label="", zero=0,
                 width=W):
    lo_d, hi_d = domain
    pts = [p for _, _, ps in groups for p in ps]
    texts = [p.text or fmt(p.value, 1, sign=True) for p in pts]
    gutter = max((text_width(p.label, SMALL) for p in pts), default=0)
    gutter = gutter + 8 if gutter else 0
    right = max(text_width(t) for t in texts) + 10
    x0, x1 = gutter + 4, width - right
    if x1 - x0 < 120:
        raise ValueError(f"plot area is {x1 - x0:.0f} units. Shorten the labels or texts")

    def sx(v):
        if not lo_d <= v <= hi_d:
            raise ValueError(f"value {v} is outside the domain {domain}")
        return x0 + (v - lo_d) * (x1 - x0) / (hi_d - lo_d)

    body, y = [], 0.0
    if series:
        leg, dy = _legend(series, y, width)
        body.append(leg)
        y += dy + 2
    desc_parts = []
    k = 0
    for glabel, note, ps in groups:
        if glabel or note:
            if text_width(glabel) + text_width(note) + 12 > width:
                raise ValueError(f"group header {glabel!r} and note {note!r} do not fit")
            body.append(_text(0, y + FONT, glabel, "fig-lab"))
            if note:
                body.append(_text(width, y + FONT, note, "fig-note", anchor="end"))
            y += FONT + 6
        top = y
        rows = []
        for p in ps:
            cy = y + 10
            t = texts[k]
            k += 1
            if p.label:
                rows.append(_text(0, cy + 3.5, p.label, "fig-gut", size=SMALL))
            if p.lo is not None and p.hi is not None:
                a, b = sx(p.lo), sx(p.hi)
                rows.append(f'<line x1="{_n(a)}" y1="{_n(cy)}" x2="{_n(b)}" y2="{_n(cy)}" '
                            f'stroke="{p.color}" stroke-width="2" stroke-linecap="round"/>')
                for e in (a, b):
                    rows.append(f'<line x1="{_n(e)}" y1="{_n(cy - 4)}" x2="{_n(e)}" '
                                f'y2="{_n(cy + 4)}" stroke="{p.color}" stroke-width="2" '
                                f'stroke-linecap="round"/>')
            rows.append(f'<circle cx="{_n(sx(p.value))}" cy="{_n(cy)}" r="4.5" '
                        f'fill="{p.color}" class="fig-ring"/>')
            rows.append(_text(width, cy + 4, t, "fig-val", anchor="end"))
            interval = (f" (interval {fmt(p.lo, 1, True)} to {fmt(p.hi, 1, True)})"
                        if p.lo is not None and p.hi is not None else "")
            who = " ".join(s for s in (glabel, p.label) if s)
            desc_parts.append(f"{who}: {t}{interval}" if who else f"{t}{interval}")
            y += 20
        bottom = y
        grid = []
        for tv in ticks:
            gx = sx(tv)
            cls = "fig-zero" if tv == zero else "fig-grid"
            grid.append(f'<line x1="{_n(gx)}" y1="{_n(top)}" x2="{_n(gx)}" y2="{_n(bottom)}" '
                        f'class="{cls}"/>')
        if zero not in ticks and lo_d <= zero <= hi_d:
            grid.append(f'<line x1="{_n(sx(zero))}" y1="{_n(top)}" x2="{_n(sx(zero))}" '
                        f'y2="{_n(bottom)}" class="fig-zero"/>')
        body.append("".join(grid) + "".join(rows))
        y += 8
    for tv in ticks:
        body.append(_text(sx(tv), y + SMALL, fmt(tv, 0, sign=tv != 0), "fig-tick",
                          anchor="middle", size=SMALL))
    y += SMALL + 4
    if axis_label:
        body.append(_text((x0 + x1) / 2, y + SMALL + 2, axis_label, "fig-tick",
                          anchor="middle", size=SMALL))
        y += SMALL + 6
    desc = title + ". " + ". ".join(desc_parts) + "."
    return _svg(name, width, y + 2, title, desc, "".join(body))


def stat_tiles(tiles):
    cells = []
    for t in tiles:
        label, value = t[0], t[1]
        note = t[2] if len(t) > 2 else ""
        v = f"{value:,}" if isinstance(value, int) else str(value)
        cells.append(f'<div class="fig-tile"><div class="ft-val">{esc(v)}</div>'
                     f'<div class="ft-lab">{esc(label)}</div>'
                     + (f'<div class="ft-note">{esc(note)}</div>' if note else "")
                     + "</div>")
    return f'<div class="fig-tiles">{"".join(cells)}</div>'


@dataclass(frozen=True)
class Box:
    id: str
    x: float
    y: float
    w: float
    h: float
    lines: tuple            # text lines, the first drawn in ink, the rest dimmed
    accent: str = None


@dataclass(frozen=True)
class Arrow:
    src: str
    dst: str
    label: str = ""


def _anchor(a, b):
    """Start and end points joining box a to box b by their facing edges."""
    ax, ay = a.x + a.w / 2, a.y + a.h / 2
    bx, by = b.x + b.w / 2, b.y + b.h / 2
    dx, dy = bx - ax, by - ay
    if abs(dx) / (a.w + b.w) >= abs(dy) / (a.h + b.h):
        s = 1 if dx > 0 else -1
        return (ax + s * a.w / 2, ay), (bx - s * b.w / 2, by)
    s = 1 if dy > 0 else -1
    return (ax, ay + s * a.h / 2), (bx, by - s * b.h / 2)


def diagram(name, boxes, arrows, title, width=W, height=200):
    by_id = {b.id: b for b in boxes}
    if len(by_id) != len(boxes):
        raise ValueError("box ids must be unique")
    mid = f"{name}-ah"
    body = [f'<defs><marker id="{esc(mid)}" viewBox="0 0 8 8" refX="7" refY="4" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0 0L8 4L0 8z" class="fig-arrowhead"/></marker></defs>']
    for b in boxes:
        if b.x < 0 or b.y < 0 or b.x + b.w > width or b.y + b.h > height:
            raise ValueError(f"box {b.id!r} falls outside {width}x{height}")
        stroke = f' style="stroke:{b.accent}"' if b.accent else ""   # inline: .fig-box sets a stroke in CSS
        body.append(f'<rect x="{_n(b.x + .5)}" y="{_n(b.y + .5)}" width="{_n(b.w - 1)}" '
                    f'height="{_n(b.h - 1)}" rx="6" class="fig-box"{stroke}/>')
        lines = list(b.lines)
        lh = FONT + 3
        y0 = b.y + b.h / 2 - lh * len(lines) / 2 + FONT - 1
        for i, ln in enumerate(lines):
            size = FONT if i == 0 else SMALL
            _fits(ln, size, b.w - 10, f"box {b.id!r} line")
            body.append(_text(b.x + b.w / 2, y0 + i * lh, ln,
                              "fig-lab" if i == 0 else "fig-gut", anchor="middle",
                              size=None if i == 0 else SMALL))
    descs = []
    for a in arrows:
        if a.src not in by_id or a.dst not in by_id:
            raise ValueError(f"arrow {a.src!r} to {a.dst!r} names an unknown box")
        (sx, sy), (ex, ey) = _anchor(by_id[a.src], by_id[a.dst])
        body.append(f'<line x1="{_n(sx)}" y1="{_n(sy)}" x2="{_n(ex)}" y2="{_n(ey)}" '
                    f'class="fig-arrow" marker-end="url(#{esc(mid)})"/>')
        if a.label:
            body.append(_text((sx + ex) / 2, (sy + ey) / 2 - 5, a.label, "fig-tick",
                              anchor="middle", size=SMALL))
        descs.append(f"{by_id[a.src].lines[0]} to {by_id[a.dst].lines[0]}"
                     + (f" ({a.label})" if a.label else ""))
    desc = (title + ". Boxes: " + ". ".join(" ".join(b.lines) for b in boxes) + ". "
            + ("Arrows: " + ". ".join(descs) + "." if descs else ""))
    return _svg(name, width, height, title, desc.strip(), "".join(body))


def _caption(s):
    out, tick = [], False
    for chunk in str(s).split("`"):
        out.append(f"<code>{esc(chunk)}</code>" if tick else esc(chunk))
        tick = not tick
    return "".join(out)


def figure(name, title, bodies, caption):
    if isinstance(bodies, str):
        bodies = [bodies]
    return (f'<figure class="fig" id="fig-{esc(name)}">'
            f'<div class="fig-title">{esc(title)}</div>'
            + '<div class="fig-bodies">'
            + "".join(f'<div class="fig-body">{b}</div>' for b in bodies) + "</div>"
            + f"<figcaption>{_caption(caption)}</figcaption></figure>")


def _col_path(x, base, w, length, color):
    """A vertical column: square at the baseline, 4 px rounded data end on top."""
    if length <= 0:
        return ""
    r = min(4.0, length, w / 2)
    top = base - length
    d = (f"M{_n(x)} {_n(base)}V{_n(top + r)}A{_n(r)} {_n(r)} 0 0 1 {_n(x + r)} {_n(top)}"
         f"H{_n(x + w - r)}A{_n(r)} {_n(r)} 0 0 1 {_n(x + w)} {_n(top + r)}V{_n(base)}Z")
    return f'<path d="{d}" fill="{color}"/>'


def columns(name, cols, title, plot_height=90, max_value=None, fmt=None, color=NEUTRAL,
            width=W):
    """One vertical column per entry, left to right, for counts over time.

    A column is (label, value), (label, value, text) or (label, value, text, long_label).
    `long_label` names the column in the text alternative, and defaults to `label`, so an
    unlabelled slot can still be named there. Every value is printed above its
    column, zeros included, in the tick colour. `label` is printed under the column and
    may be "" to leave a slot unlabelled, which is how a long series names only some of
    its slots. Labels that would overlap, or a value too wide for its slot, raise.

        columns("x", [("Sep", 3), ("", 0), ("", 5)], title="Sessions per week")
    """
    fmt = fmt or _default_fmt
    norm = [(c[0], c[1], c[2] if len(c) > 2 and c[2] is not None else fmt(c[1]),
             c[3] if len(c) > 3 else c[0]) for c in cols]
    if not norm:
        raise ValueError("columns needs at least one column")
    top = max_value if max_value is not None else max(v for _, v, _, _ in norm) or 1
    pitch = width / len(norm)
    bw = min(BAR * 2, pitch * 0.7)
    head = SMALL + 6
    base = head + plot_height
    body = [f'<line x1="0" y1="{_n(base + .5)}" x2="{_n(width)}" y2="{_n(base + .5)}" '
            f'class="fig-axis"/>']
    last_end = None
    for i, (label, value, text, _) in enumerate(norm):
        cx = pitch * i + pitch / 2
        _fits(text, SMALL, pitch, "column value")
        length = plot_height * max(value, 0) / top
        body.append(_col_path(cx - bw / 2, base, bw, length, color))
        body.append(_text(cx, base - length - 4, text,
                          "fig-val" if value else "fig-tick", anchor="middle", size=SMALL))
        if label:
            half = text_width(label, SMALL) / 2
            start = max(0.0, cx - half)
            if start + 2 * half > width + 1e-9:
                start = width - 2 * half
            if last_end is not None and start < last_end + 4:
                raise ValueError(f"column label {label!r} overlaps the label before it")
            body.append(_text(start, base + SMALL + 5, label, "fig-tick", size=SMALL))
            last_end = start + 2 * half
    height = base + SMALL + 9
    desc = title + ". " + ". ".join(
        (f"{long}: {text}" if long else text) for _, _, text, long in norm) + "."
    return _svg(name, width, height, title, desc, "".join(body))
