"""Generated figures for the public site.

A markdown document rendered by build_site.py can carry a marker line, exactly

    <!-- figure: <name> -->

on a line of its own. md_doc() replaces that line with the HTML the figure named <name>
returns. GitHub does not render HTML comments, so the same markdown still reads normally
there. An unknown name, or a line that starts like a marker and does not match the form,
raises FigureError and stops the build.

ADDING A FIGURE. Write a new module in this directory. Nothing else needs editing, because
every sibling module is imported when this package is imported, in sorted order. Register
each figure with the decorator:

    from site_figures import register
    from site_figures import svg

    @register("corpus-records-by-category")
    def records_by_category(ctx):
        rows = [("network", 61), ("audio-input", 40)]
        return svg.figure(ctx.name, "Records per category",
                          svg.hbar(ctx.name, rows, title="Records per category"),
                          "Counted from research/data/problems.jsonl at build time.")

A figure function takes one argument, a FigureContext, and returns an HTML string: a
<figure> holding inline SVG (or HTML for stat tiles) and a <figcaption>. svg.figure()
builds that wrapper. Compute every number from tracked files under ctx.repo at build
time. Never type a result into a module. Output must be deterministic, so iterate in a
fixed order and format numbers with a fixed precision.

Names are lowercase letters, digits and hyphens. Prefix a name with the page it belongs
to (results-, corpus-, models-) so two modules cannot collide by accident. A duplicate
name raises at import time.
"""
import importlib
import pkgutil
import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MARKER = re.compile(r"^<!-- figure: ([a-z0-9][a-z0-9-]*) -->$")
MARKER_START = "<!-- figure:"


class FigureError(Exception):
    """A marker that names no registered figure, or a malformed marker line."""


@dataclass(frozen=True)
class FigureContext:
    name: str            # the figure being rendered, for unique SVG ids
    repo: Path           # repository root, for reading tracked data
    source: str          # repo-relative path of the markdown file holding the marker


REGISTRY = {}


def register(name):
    """Decorator: register `fn(ctx) -> html` under `name`."""
    if not NAME.match(name):
        raise FigureError(f"figure name {name!r} must match {NAME.pattern}")

    def deco(fn):
        if name in REGISTRY:
            raise FigureError(f"figure {name!r} is registered twice")
        REGISTRY[name] = fn
        return fn
    return deco


def is_marker(line):
    """True for any line that starts like a figure marker, well formed or not."""
    return line.strip().startswith(MARKER_START)


def render(name, source="", repo=REPO):
    fn = REGISTRY.get(name)
    if fn is None:
        known = ", ".join(sorted(REGISTRY)) or "none"
        raise FigureError(f"{source or '<text>'}: unknown figure {name!r}. Registered: {known}")
    return fn(FigureContext(name=name, repo=repo, source=source))


def render_marker(line, source="", repo=REPO):
    """Render the figure a marker line names. Raises FigureError on any malformed line."""
    m = MARKER.match(line.strip())
    if not m:
        raise FigureError(f"{source or '<text>'}: malformed figure marker {line.strip()!r}. "
                          "The form is exactly '<!-- figure: <name> -->'")
    return render(m.group(1), source, repo)


def _discover():
    for mod in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if mod.name == "svg" or mod.name.startswith("_"):
            continue
        importlib.import_module(f"{__name__}.{mod.name}")


_discover()
