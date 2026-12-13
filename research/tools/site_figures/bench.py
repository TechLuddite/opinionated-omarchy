"""Figures for skillbench/README.md, skillbench/MODELS.md and skillbench/ZEN.md.

Three sources, and nothing typed in:

- The bench charts count from skillbench/benches/*.yaml at build time. The site build is
  stdlib only and the bench loader needs PyYAML, so read_bench() below is a small reader for
  the few fields these charts use: the top-level `name`, `lane` and `control`, and per task
  the length of its `checks:` and `post:` lists. It reads block YAML by indentation and
  raises on anything it does not understand rather than guessing.
- The MODELS.md and ZEN.md charts parse the tables and the few numbers they plot from the
  page they sit on, so the figure and the page cannot disagree. A table that has lost a
  column or a row raises.
- The typed-lane charts count from the tracked export, skillbench/results/runs.jsonl and
  cases.jsonl. A typed run is one whose params carry "input": "typed", and its cases record
  the model as <alias>@<harness>.
- The diagrams draw what the page's own text describes, and no more.

Names carry the page: skillbench- for skillbench/README.md, models- and zen- for the other
two.
"""
import functools
import json
import re
from pathlib import Path

from site_figures import register
from site_figures import svg
from site_figures.svg import Arrow, BAR, Box, FONT, SMALL, _n, _svg, _text, esc, text_width

PASS = svg.SKILL      # a gate cleared. The pair passes the dataviz validator on #0c1119
FAIL = svg.CONTROL    # a gate failed, drawn as a hollow ring so shape also carries it


# ---------------------------------------------------------------------------------------
# A reader for the bench YAML, limited to what the charts need.

class BenchYamlError(ValueError):
    pass


_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:\s+(.*))?$")


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _content(lines):
    """(index, indent, stripped) for every line that carries structure."""
    out = []
    for i, raw in enumerate(lines):
        if "\t" in raw[:_indent(raw) + 1]:
            raise BenchYamlError(f"line {i + 1}: tab in indentation")
        s = raw.strip()
        if s and not s.startswith("#"):
            out.append((i, _indent(raw), s))
    return out


def _scalar(v):
    v = (v or "").split(" #", 1)[0].strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1]
    return v


def _count_list(content, k, key_indent, where):
    """Items of the block list whose key line is content[k]. Returns (count, next k)."""
    _, _, s = content[k]
    rest = _KEY.match(s if not s.startswith("- ") else s[2:]).group(2)
    rest = (rest or "").split(" #", 1)[0].strip()
    k += 1
    if rest:
        if rest == "[]":
            return 0, k
        raise BenchYamlError(f"{where}: an inline list is not supported here ({rest[:30]!r})")
    if k >= len(content):
        return 0, k
    _, ind, s = content[k]
    if not s.startswith("- ") and s != "-":
        return 0, k
    if ind < key_indent:
        return 0, k
    item = ind
    n = 0
    while k < len(content):
        _, ind, s = content[k]
        if ind < item or (ind == item and not (s.startswith("- ") or s == "-")):
            break
        if ind == item:
            n += 1
        k += 1
    return n, k


def read_bench(path):
    """{'name', 'lane', 'control', 'tasks': [{'id', 'checks', 'post'}]} from a bench file."""
    path = Path(path)
    content = _content(path.read_text(encoding="utf-8").split("\n"))
    top, tasks = {}, None
    k = 0
    while k < len(content):
        i, ind, s = content[k]
        if ind != 0 or s.startswith("- "):
            k += 1
            continue
        m = _KEY.match(s)
        if not m:
            k += 1
            continue
        key = m.group(1)
        if key != "tasks":
            top[key] = _scalar(m.group(2))
            k += 1
            continue
        tasks, k = _read_tasks(content, k + 1, f"{path.name}:{i + 1}")
    if tasks is None:
        raise BenchYamlError(f"{path.name}: no top-level tasks:")
    control = top.get("control", "false").lower()
    if control not in ("true", "false", ""):
        raise BenchYamlError(f"{path.name}: control: {control!r}")
    return {"name": top.get("name", ""), "lane": top.get("lane") or "chat",
            "control": control == "true", "tasks": tasks}


def _read_tasks(content, k, where):
    if k >= len(content) or not content[k][2].startswith("- "):
        raise BenchYamlError(f"{where}: tasks: is not followed by a list")
    item = content[k][1]
    tasks = []
    while k < len(content):
        i, ind, s = content[k]
        if ind < item or (ind == item and not s.startswith("- ")):
            break
        if ind == item:                      # "- id: x" opens a task
            m = _KEY.match(s[2:])
            if not m:
                raise BenchYamlError(f"line {i + 1}: a task must open with a key")
            task = {"id": None, "checks": 0, "post": 0}
            tasks.append(task)
            key_indent = item + 2
            if m.group(1) == "id":
                task["id"] = _scalar(m.group(2))
            if m.group(1) in ("checks", "post"):
                task[m.group(1)], k = _count_list(content, k, key_indent, f"line {i + 1}")
                continue
            k += 1
            continue
        if ind == item + 2:
            m = _KEY.match(s)
            if m and m.group(1) == "id":
                tasks[-1]["id"] = _scalar(m.group(2))
            if m and m.group(1) in ("checks", "post"):
                tasks[-1][m.group(1)], k = _count_list(content, k, ind, f"line {i + 1}")
                continue
        k += 1
    for t in tasks:
        if not t["id"]:
            raise BenchYamlError(f"{where}: a task has no id")
    return tasks, k


# Benches that test the bench setup and measure nothing. They are not part of the suite the
# site describes, and skillbench/tools/export_results.py keeps their runs out of the export.
SETUP_BENCHES = ("preflight-canary",)


@functools.lru_cache(maxsize=None)
def benches(repo):
    """Every bench in skillbench/benches/ that measures something, sorted by file name."""
    out = []
    for p in sorted((Path(repo) / "skillbench" / "benches").glob("*.yaml")):
        if p.stem in SETUP_BENCHES:
            continue
        b = read_bench(p)
        if b["name"] != p.stem:
            raise BenchYamlError(f"{p.name}: name {b['name']!r} does not match the file")
        out.append(b)
    return tuple(out)


def assertions(b):
    """The graded assertions a bench carries: checks: on the chat lane, post: on agentic."""
    return sum(t["post" if b["lane"] == "agentic" else "checks"] for t in b["tasks"])


# ---------------------------------------------------------------------------------------
# Markdown tables and numbers, read from the page a figure sits on.

def page(repo, rel):
    return (Path(repo) / rel).read_text(encoding="utf-8")


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _clean(cell):
    return cell.replace("**", "").replace("`", "").strip()


def md_table(text, header):
    """Rows of the first pipe table whose cleaned header cells equal `header`, as dicts."""
    lines = text.split("\n")
    want = [h.lower() for h in header]
    for i, line in enumerate(lines[:-1]):
        if not line.lstrip().startswith("|"):
            continue
        if [_clean(c).lower() for c in _cells(line)] != want:
            continue
        if not re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            continue
        rows = []
        for row in lines[i + 2:]:
            if not row.lstrip().startswith("|"):
                break
            cells = [_clean(c) for c in _cells(row)]
            if len(cells) != len(header):
                raise ValueError(f"table {header}: row {row!r} has {len(cells)} cells")
            rows.append(dict(zip(header, cells)))
        if not rows:
            raise ValueError(f"table {header} has no rows")
        return rows
    raise ValueError(f"no table with header {header}")


def md_number(text, pattern, what):
    m = re.search(pattern, text)
    if not m:
        raise ValueError(f"cannot find {what} on the page (pattern {pattern!r})")
    return m


_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}


def word_number(w):
    w = w.lower()
    if w.isdigit():
        return int(w)
    if w not in _WORDS:
        raise ValueError(f"{w!r} is not a number word this reader knows")
    return _WORDS[w]


def _list(xs):
    xs = [str(x) for x in xs]
    return " and ".join(xs) if len(xs) <= 2 else ", ".join(xs[:-1]) + " and " + xs[-1]


# ---------------------------------------------------------------------------------------
# The typed lane, read from the tracked export.

def _export(repo, name):
    path = Path(repo) / "skillbench" / "results" / name
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def typed_export(repo):
    """(typed runs by id, their cases) from skillbench/results/."""
    runs = {r["id"]: r for r in _export(repo, "runs.jsonl")
            if (r.get("params") or {}).get("input") == "typed"}
    if not runs:
        raise ValueError("skillbench/results/runs.jsonl holds no typed run")
    cases = [c for c in _export(repo, "cases.jsonl") if c["run_id"] in runs]
    for c in cases:
        if "@" not in c["model"]:
            raise ValueError(f"typed case {c['id']} records model {c['model']!r} without a "
                             "harness")
    return runs, cases


# How a typed case ended, in the order the chart stacks them. The error strings are the
# ones skillbench/app/runner.py writes. Anything not matched is the bench's own failure.
OUTCOMES = ("finished", "ended by the runner", "harness or server error", "setup error")
OUTCOME_SHORT = ("finished", "ended", "harness", "setup")
OUTCOME_COLORS = (PASS, FAIL, svg.BARE, svg.NEUTRAL)


def typed_outcome(case):
    if case["status"] == "ok":
        return 0
    e = (case.get("error") or "").lower()
    if "exceeded" in e or "stalled" in e:          # the time limit, a stall or a loop
        return 1
    if "ended the turn with an error" in e:        # pi or opencode reported the failure
        return 2
    return 3


def typed_by_model(repo):
    """[(model@harness, [count per outcome], first run, last run, runs)], by first run."""
    runs, cases = typed_export(repo)
    agg = {}
    for c in cases:
        a = agg.setdefault(c["model"], {"n": [0] * len(OUTCOMES), "runs": set()})
        a["n"][typed_outcome(c)] += 1
        a["runs"].add(c["run_id"])
    out = [(m, a["n"], min(a["runs"]), max(a["runs"]), len(a["runs"])) for m, a in agg.items()]
    out.sort(key=lambda r: (r[2], r[0]))
    return out


def _wrapped_legend(series, y, width):
    """Swatch and label pairs, wrapped onto as many lines as they need."""
    out, x, lines = [], 0.0, 1
    for label, color in series:
        need = 14 + text_width(label, SMALL) + 16
        if x and x + need > width + 16:
            x, lines = 0.0, lines + 1
        ly = y + (lines - 1) * 16
        out.append(f'<rect x="{_n(x)}" y="{_n(ly)}" width="10" height="10" rx="2" '
                   f'fill="{color}"/>')
        out.append(_text(x + 14, ly + 9, label, "fig-leg", size=SMALL))
        x += need
    return "".join(out), lines * 16 + 4


def _stacked(name, rows, series, title, width=svg.W):
    """One stacked horizontal bar per row, with its total at the end and a note under it.

    A row is (label, [count per series], note, right). `right` is a short gutter note set
    flush right on the label's line. Zero counts draw nothing.
    """
    body, y = [], 0.0
    leg, dy = _wrapped_legend(series, y, width)
    body.append(leg)
    y += dy + 4
    totals = [f"{sum(vals):,}" for _, vals, _, _ in rows]
    room = max(text_width(t) for t in totals) + 8
    span = width - room
    top = max(sum(vals) for _, vals, _, _ in rows) or 1
    first_bar, descs = None, []
    for (label, vals, note, right), total in zip(rows, totals):
        svg._fits(label, FONT, width - text_width(right, SMALL) - 8, "label")
        svg._fits(note, SMALL, width, "note")
        body.append(_text(0, y + FONT, label, "fig-lab"))
        body.append(_text(width, y + FONT, right, "fig-gut", anchor="end", size=SMALL))
        by = y + FONT + 5
        first_bar = by if first_bar is None else first_bar
        x = 0.0
        for v, (_, color) in zip(vals, series):
            length = span * v / top
            if length > 0:
                body.append(f'<rect x="{_n(x)}" y="{_n(by)}" width="{_n(length)}" '
                            f'height="{BAR}" fill="{color}"/>')
            x += length
        body.append(_text(x + 6, by + BAR - 2, total, "fig-val"))
        body.append(_text(0, by + BAR + SMALL + 3, note, "fig-gut", size=SMALL))
        descs.append(f"{label}, {right}: {total} cases, " + ", ".join(
            f"{v} {s}" for v, (s, _) in zip(vals, series)))
        y = by + BAR + SMALL + 14
    height = y - 6
    body.insert(0, f'<line x1="0.5" y1="{_n(first_bar - 2)}" x2="0.5" y2="{_n(height)}" '
                   f'class="fig-axis"/>')
    return _svg(name, width, height, title, title + ". " + ". ".join(descs) + ".",
                "".join(body))


# ---------------------------------------------------------------------------------------
# skillbench/README.md

README = "skillbench/README.md"


def suite_counts(repo):
    """{(lane, control): number of benches}."""
    out = {}
    for b in benches(repo):
        key = (b["lane"], b["control"])
        out[key] = out.get(key, 0) + 1
    return out


@register("skillbench-suite")
def fig_suite(ctx):
    c = suite_counts(ctx.repo)
    lanes = [("chat", "chat lane"), ("agentic", "agentic lane")]
    unknown = {lane for lane, _ in c} - {lane for lane, _ in lanes}
    if unknown:
        raise ValueError(f"bench lanes {sorted(unknown)} have no place in this figure")
    groups = [(label, [c.get((lane, False), 0), c.get((lane, True), 0)]) for lane, label in lanes]
    top = max(v for _, vs in groups for v in vs)
    chart = svg.paired_bars(ctx.name, groups,
                            [("control: false", svg.OMARCHY), ("control: true", svg.CONTROL)],
                            "Benches per lane, by control flag", max_value=top)
    total = sum(c.values())
    controls = sum(v for (_, ctl), v in c.items() if ctl)
    cap = (f"Counted from the {total} files in `skillbench/benches/` at build time. {controls} "
           "carry `control: true`. A control is general Linux the skill says nothing about, so "
           "the skill should barely move it. Every lane has at least one.")
    return svg.figure(ctx.name, "The suite, by lane and by control flag", chart, cap)


def _assertion_rows(repo, lane):
    rows = []
    for b in benches(repo):
        if b["lane"] != lane:
            continue
        n, t = assertions(b), len(b["tasks"])
        label = b["name"] + (" (control)" if b["control"] else "")
        rows.append((label, n, f"{n} in {t} task{'s' if t != 1 else ''}",
                     svg.CONTROL if b["control"] else svg.OMARCHY))
    rows.sort(key=lambda r: (-r[1], r[0]))
    return rows


@register("skillbench-chat-checks")
def fig_chat_checks(ctx):
    rows = _assertion_rows(ctx.repo, "chat")
    chart = svg.hbar(ctx.name, rows, "checks: per chat-lane bench, and tasks per bench")
    n_tasks = sum(len(b["tasks"]) for b in benches(ctx.repo) if b["lane"] == "chat")
    cap = (f"Each bar counts the `checks:` entries across a chat-lane bench's tasks. Amber marks "
           f"a control. The {len(rows)} chat benches hold {n_tasks} tasks and "
           f"{sum(r[1] for r in rows)} checks, counted from `skillbench/benches/*.yaml` at build "
           "time.")
    return svg.figure(ctx.name, "What the chat lane checks", chart, cap)


@register("skillbench-agentic-post")
def fig_agentic_post(ctx):
    rows = _assertion_rows(ctx.repo, "agentic")
    chart = svg.hbar(ctx.name, rows, "post: assertions per agentic bench, and tasks per bench")
    n_tasks = sum(len(b["tasks"]) for b in benches(ctx.repo) if b["lane"] == "agentic")
    cap = (f"Each bar counts the `post:` assertions across an agentic bench's tasks. Each one runs "
           f"on the VM after the agent stops. Amber marks a control. The {len(rows)} agentic "
           f"benches hold {n_tasks} tasks and {sum(r[1] for r in rows)} assertions, counted from "
           "`skillbench/benches/*.yaml` at build time.")
    return svg.figure(ctx.name, "What the agentic lane asserts on the machine", chart, cap)


@register("skillbench-paired-run")
def fig_paired_run(ctx):
    run = svg.diagram(f"{ctx.name}-run", [
        Box("bench", 70, 0, 200, 40, ("one bench", "the same tasks and models")),
        Box("bare", 0, 76, 150, 40, ("bare arm", "variant none"), svg.BARE),
        Box("skill", 190, 76, 150, 40, ("skill arm", "skill:omarchy"), svg.SKILL),
        Box("lift", 50, 160, 240, 40, ("compare the arms", "the same checks grade both")),
    ], [Arrow("bench", "bare"), Arrow("bench", "skill"),
        Arrow("bare", "lift"), Arrow("skill", "lift")],
        "A paired run: one bench, two variants, the same checks", height=200)
    ctl = svg.diagram(f"{ctx.name}-ctl", [
        Box("om", 0, 0, 150, 40, ("Omarchy benches", "lift"), svg.OMARCHY),
        Box("co", 190, 0, 150, 40, ("control benches", "lift"), svg.CONTROL),
        Box("cmp", 30, 84, 280, 56, ("set the lifts side by side",
                                     "controls should barely move",
                                     "equal lifts mean answer length")),
    ], [Arrow("om", "cmp"), Arrow("co", "cmp")],
        "Why control benches exist", height=140)
    cap = ("A run executes every task for every model, variant and repeat, and grades every "
           "answer. The two arms are compared inside the run, under identical conditions. "
           "Controls are general Linux the skill says nothing about. If a change lifts them as "
           "much as the Omarchy benches, it is measuring answer length.")
    return svg.figure(ctx.name, "How a paired run separates the skill from noise", [run, ctl], cap)


@register("skillbench-lanes")
def fig_lanes(ctx):
    c = suite_counts(ctx.repo)
    n_chat = sum(v for (lane, _), v in c.items() if lane == "chat")
    n_agent = sum(v for (lane, _), v in c.items() if lane == "agentic")
    boxes = [
        Box("c1", 0, 0, 160, 40, ("chat lane", f"{n_chat} benches")),
        Box("c2", 0, 70, 160, 40, ("model replies", "to one prompt")),
        Box("c3", 0, 140, 160, 40, ("checks:", "what it says"), svg.BARE),
        Box("a1", 180, 0, 160, 40, ("agentic lane", f"{n_agent} benches")),
        Box("a2", 180, 70, 160, 40, ("agent acts", "on a real test VM")),
        Box("a3", 180, 140, 160, 40, ("post:", "what it does"), svg.SKILL),
    ]
    arrows = [Arrow("c1", "c2"), Arrow("c2", "c3"), Arrow("a1", "a2"), Arrow("a2", "a3")]
    d = svg.diagram(ctx.name, boxes, arrows, "The two lanes and what each one grades",
                    height=180)
    cap = ("The chat lane reads the reply, so a model that names the right tool and would then "
           "fumble the edit scores the same as one that would not. The agentic lane lets the "
           "agent act on a real Omarchy test VM and then asserts on the machine. Bench counts "
           "come from the `lane:` field in `skillbench/benches/*.yaml`.")
    return svg.figure(ctx.name, "Two lanes: what a model says, and what an agent does", d, cap)


@register("skillbench-case-flow")
def fig_case_flow(ctx):
    steps = [
        ("acquire", ("acquire a VM", "a case owns its machine")),
        ("restore", ("restore declared paths", "from a tar taken at run start")),
        ("seed", ("run seed:", "shell, as the bench user")),
        ("agent", ("pi --print --skill <bundle>", "in a tmux window")),
        ("post", ("evaluate post:", "over ssh")),
        ("release", ("release the VM",)),
    ]
    boxes, arrows, y = [], [], 0
    for i, (sid, lines) in enumerate(steps):
        accent = svg.SKILL if sid == "post" else None
        boxes.append(Box(sid, 40, y, 260, 38, lines, accent))
        if i:
            arrows.append(Arrow(steps[i - 1][0], sid))
        y += 56
    d = svg.diagram(ctx.name, boxes, arrows, "One agentic case, from VM to grade",
                    height=y - 18)
    cap = ("The order follows the runner. The restore covers only the paths a bench declares "
           "under `defaults.vm.restore`, so anything outside them persists between cases. A "
           "full disk reset stays an operator action between runs.")
    return svg.figure(ctx.name, "How one agentic case runs", d, cap)


@register("skillbench-typed-flow")
def fig_typed_flow(ctx):
    steps = [
        ("restore", ("restore, then run seed:", "the same as a headless case")),
        ("skills", ("hide or show stock skills", "none: an empty tmpfs over them")),
        ("open", ("open the harness TUI", "a floating foot window")),
        ("type", ("type the prompt", "wtype, focus checked twice")),
        ("ret", ("press Return", "together: every VM at once")),
        ("wait", ("wait for the turn to end", "a look at the screen a minute")),
        ("post", ("evaluate post:", "over ssh")),
    ]
    boxes, arrows, y = [], [], 0
    for i, (sid, lines) in enumerate(steps):
        accent = svg.SKILL if sid == "post" else None
        boxes.append(Box(sid, 40, y, 260, 38, lines, accent))
        if i:
            arrows.append(Arrow(steps[i - 1][0], sid))
        y += 56
    flow = svg.diagram(f"{ctx.name}-case", boxes, arrows, "One typed case, from VM to grade",
                       height=y - 18)
    pair = svg.diagram(f"{ctx.name}-pair", [
        Box("a", 0, 0, 150, 40, ("VM one, model A", "types, then holds")),
        Box("b", 190, 0, 150, 40, ("VM two, model B", "types, then holds")),
        Box("gate", 40, 80, 260, 40, ("StartGate", "the last VM to arrive opens it")),
        Box("ret", 40, 156, 260, 40, ("Return on every VM", "a few milliseconds apart")),
        Box("next", 40, 232, 260, 40, ("the next variant starts", "when every VM has finished"),
            svg.SKILL),
    ], [Arrow("a", "gate"), Arrow("b", "gate"), Arrow("gate", "ret"), Arrow("ret", "next")],
        "A side by side step, params.together", height=272)
    cap = ("The order follows `_one_typed_case` in `app/runner.py` and `VM.run_typed` in "
           "`app/vm.py`. A typed case ends when the harness's session record shows the turn "
           "over, at the time limit, or when the runner finds a stall or a loop. The second "
           "diagram applies only to a run with `params.together`, where each VM has its own "
           "model and its own server.")
    return svg.figure(ctx.name, "How one typed case runs", [flow, pair], cap)


@register("skillbench-typed-cases")
def fig_typed_cases(ctx):
    runs, cases = typed_export(ctx.repo)
    per = {}
    for c in cases:
        bench = runs[c["run_id"]]["bench"]
        per.setdefault(bench, {}).setdefault(c["variant"], 0)
        per[bench][c["variant"]] += 1
    known = {b["name"] for b in benches(ctx.repo)}
    stray = sorted(set(per) - known)
    if stray:
        raise ValueError(f"typed runs name benches that are not in skillbench/benches/: {stray}")
    order = sorted(per, key=lambda b: (-sum(per[b].values()), b))
    groups = [(b, [per[b].get("none", 0), per[b].get("stock", 0),
                   per[b].get("skill:this-device-and-os", 0)]) for b in order]
    top = max(v for _, vs in groups for v in vs)
    chart = svg.paired_bars(
        ctx.name, groups,
        [("none", svg.BARE), ("stock", svg.SKILL), ("tdos", svg.CONTROL)],
        "Typed cases per bench, by variant", max_value=top)
    other = sum(n for b in per.values() for v, n in b.items()
                if v not in ("none", "stock", "skill:this-device-and-os"))
    other_names = sorted({v for b in per.values() for v in b
                          if v not in ("none", "stock", "skill:this-device-and-os")})
    lo, hi = min(runs), max(runs)
    cap = (f"Counted at build time from the {len(runs)} typed runs in `skillbench/results/`, "
           f"runs {lo} to {hi}, {len(cases):,} cases in all. `tdos` is `skill:this-device-and-os`. "
           "Aborted and void runs stay in the export and are counted. Canary runs are not exported.")
    if other:
        cap += (f" A further {other} cases ran the {_list(f'`{v}`' for v in other_names)} "
                "variant in the first typed runs, before the `stock` variant existed, and are "
                "not drawn.")
    return svg.figure(ctx.name, "What the typed lane has run", chart, cap)


# ---------------------------------------------------------------------------------------
# skillbench/MODELS.md

MODELS = "skillbench/MODELS.md"
MODEL_COLS = ["model", "params", "disk", "on GPU", "score", "time", "verdict", "what happened"]


def model_rows(repo):
    return md_table(page(repo, MODELS), MODEL_COLS)


def model_gates(row):
    """What the table row says about gates 1 and 2 and the score, as data."""
    tools = "no tools" not in row["verdict"]
    gpu = row["on GPU"]
    on_gpu = None if gpu == "n/a" else gpu == "100%"
    score = row["score"]
    m = re.fullmatch(r"(\d+)/(\d+)", score)
    full = None if not m else m.group(1) == m.group(2)
    return {"tools": tools, "on_gpu": on_gpu, "score": score, "full": full,
            "capable": "capable" in row["verdict"]}


def gate_counts(repo):
    rows = model_rows(repo)
    g = [model_gates(r) for r in rows]
    tools = [x for x in g if x["tools"]]
    gpu = [x for x in tools if x["on_gpu"]]
    capable = [x for x in gpu if x["full"] and x["capable"]]
    # The funnel is drawn as nested sets. Refuse to draw it if the table says otherwise.
    if any(x["capable"] and not (x["tools"] and x["on_gpu"] and x["full"]) for x in g):
        raise ValueError("MODELS.md marks a model capable that fails gate 1 or 2 or scores "
                         "below full marks. The funnel would misdraw it.")
    floor = [x for x in g if x["full"] is False]
    return {"rows": len(rows), "tools": len(tools), "gpu": len(gpu),
            "capable": len(capable), "floor": len(floor),
            "floor_scores": sorted({x["score"] for x in floor})}


@register("models-gate-funnel")
def fig_gate_funnel(ctx):
    c = gate_counts(ctx.repo)
    rows = [("models in the table", c["rows"]),
            ("gate 1: declare tool support", c["tools"]),
            ("gate 2: also fit on the GPU", c["gpu"]),
            ("and scored full marks", c["capable"], None, PASS)]
    if c["floor"] != c["tools"] - c["capable"]:
        raise ValueError("MODELS.md: a model that ran neither solved the task nor scored "
                         "below full marks")
    chart = svg.hbar(ctx.name, rows, "Models left after each gate")
    cap = (f"Parsed from the results table of the 2026-09-02 scan on this page at build time. "
           f"Of the {c['gpu']} models "
           f"that declare tools and fit on the card, {c['capable']} scored full marks. Every other "
           f"model that ran scored {_list(c['floor_scores'])}, the do-nothing floor, so a score "
           "alone cannot say which gate stopped it.")
    return svg.figure(ctx.name, "How many models clear each gate", chart, cap)


def _gate_matrix(name, rows, title):
    cols = [("tools", 44), ("on GPU", 52), ("score", 40), ("time", 40)]
    label_w = max(text_width(r["model"]) for r in rows) + 8
    room = svg.W - label_w
    need = sum(w for _, w in cols)
    if need > room + 1e-9:
        raise ValueError(f"gate matrix needs {need} units for columns and has {room:.0f}")
    gap = (room - need) / len(cols)
    xs, x = [], label_w
    for _, w in cols:
        xs.append(x + gap)
        x += w + gap
    body = []
    leg_series = [("passes", PASS), ("fails", FAIL)]
    lx = 0.0
    for label, color in leg_series:
        if label == "passes":
            body.append(f'<circle cx="{_n(lx + 5)}" cy="5" r="4.5" fill="{color}"/>')
        else:
            body.append(f'<circle cx="{_n(lx + 5)}" cy="5" r="3.5" fill="none" '
                        f'stroke="{color}" stroke-width="2"/>')
        body.append(_text(lx + 14, 9, label, "fig-leg", size=SMALL))
        lx += 14 + text_width(label, SMALL) + 16
    body.append(_text(lx, 9, "no mark: not reached", "fig-leg", size=SMALL))
    y = 26
    for (h, _), cx in zip(cols, xs):
        body.append(_text(cx, y + SMALL, h, "fig-tick", size=SMALL))
    y += SMALL + 6
    body.append(f'<line x1="0" y1="{_n(y)}" x2="{_n(svg.W)}" y2="{_n(y)}" class="fig-grid"/>')
    y += 4
    descs = []
    for r in rows:
        g = model_gates(r)
        cy = y + 9
        body.append(_text(0, cy + 4, r["model"], "fig-lab"))
        cells = [
            (g["tools"], "yes" if g["tools"] else "no"),
            (g["on_gpu"], r["on GPU"]),
            (g["full"], r["score"]),
            ("text", r["time"]),
        ]
        for (state, txt), cx in zip(cells, xs):
            tx = cx
            if state is True:
                body.append(f'<circle cx="{_n(cx + 4)}" cy="{_n(cy)}" r="4.5" fill="{PASS}"/>')
                tx = cx + 12
            elif state is False:
                body.append(f'<circle cx="{_n(cx + 4)}" cy="{_n(cy)}" r="3.5" fill="none" '
                            f'stroke="{FAIL}" stroke-width="2"/>')
                tx = cx + 12
            elif state is None:
                tx = cx + 12
            body.append(_text(tx, cy + 4, txt, "fig-lab" if state != "text" else "fig-gut",
                              size=SMALL))
        descs.append(f"{r['model']}: tools {'yes' if g['tools'] else 'no'}, on GPU {r['on GPU']}, "
                     f"score {r['score']}, time {r['time']}")
        y += 19
    body.append(f'<line x1="{_n(label_w - 4)}" y1="26" x2="{_n(label_w - 4)}" y2="{_n(y)}" '
                f'class="fig-axis"/>')
    desc = title + ". " + ". ".join(descs) + "."
    return _svg(name, svg.W, y + 2, title, desc, "".join(body))


@register("models-gate-matrix")
def fig_gate_matrix(ctx):
    rows = model_rows(ctx.repo)
    for r in rows:
        for col, w in (("on GPU", 52), ("score", 40), ("time", 40)):
            if (0 if col == "time" else 12) + text_width(r[col], SMALL) > w:
                raise ValueError(f"{r['model']}: {col} {r[col]!r} does not fit its column")
    chart = _gate_matrix(ctx.name, rows, "Each model against gates 1 and 2, with its score")
    c = gate_counts(ctx.repo)
    cap = (f"One row per model in the results table of the 2026-09-02 scan, parsed from this "
           f"page at build time, {c['rows']} rows. Tools passes unless the verdict is no tools. On GPU passes at "
           "100%. Score passes at full marks. A model with no tool support never ran, so it has "
           "no GPU share, score or time.")
    return svg.figure(ctx.name, "Every model against the gates", chart, cap)


TYPED_COLS = ["model", "alias", "server", "window", "card in use", "effort"]


def typed_model_rows(repo):
    rows = md_table(page(repo, MODELS), TYPED_COLS)
    for r in rows:
        if not re.fullmatch(r"\d+(\.\d+)? GiB", r["card in use"]):
            raise ValueError(f"MODELS.md: {r['alias']}: card in use {r['card in use']!r} is not "
                             "a GiB figure")
    return rows


CARD_GIB = 24


@register("models-typed-card")
def fig_typed_card(ctx):
    rows = typed_model_rows(ctx.repo)
    data = []
    for r in rows:
        gib = float(r["card in use"].split()[0])
        if gib > CARD_GIB:
            raise ValueError(f"MODELS.md: {r['alias']} uses more than the {CARD_GIB} GiB card")
        data.append((r["model"], gib, f"{gib:.1f} of {CARD_GIB} GiB"))
    chart = svg.hbar(ctx.name, data, f"Card memory in use with each model loaded, of {CARD_GIB} "
                     "GiB", max_value=CARD_GIB)
    spare = min(CARD_GIB - v for _, v, _ in data)
    cap = (f"Parsed from the table on this page at build time, {len(rows)} models. Each bar is "
           f"the whole card in use with the model loaded, the desktop included, against the "
           f"{CARD_GIB} GiB of the RTX 3090. The fullest leaves {spare:.1f} GiB free, so a window "
           "that takes card memory during a run could push it over.")
    return svg.figure(ctx.name, "Gate 2 for the typed lane's models", chart, cap)


@register("models-typed-cases")
def fig_typed_cases_by_model(ctx):
    data = typed_by_model(ctx.repo)
    rows = []
    for model, n, lo, hi, nruns in data:
        parts = [f"{v} {s}" for v, s in zip(n, OUTCOME_SHORT) if v]
        span = f"run {lo}" if lo == hi else f"runs {lo} to {hi}"
        rows.append((model, n, ", ".join(parts), span))
    chart = _stacked(ctx.name, rows, list(zip(OUTCOMES, OUTCOME_COLORS)),
                     "Typed cases per model and harness, by how each ended")
    total = sum(sum(n) for _, n, *_ in data)
    finished = [n[0] for _, n, *_ in data]
    cap = (f"Counted at build time from `skillbench/results/cases.jsonl`, {total:,} typed cases "
           f"across {len(data)} model and harness pairs, oldest first. Every pair finished at "
           f"least {min(finished)} turns with no error. Ended means the runner stopped the case at the time limit, on a stall or on a "
           "loop, and the machine was graded as it stood. A harness or server error is one the "
           "harness reported, a context overflow or a broken stream. A setup error is the "
           "bench's: a seed, the typing, focus or the VM. Aborted and void runs are counted. "
           "Scores are on the results page.")
    return svg.figure(ctx.name, "Every typed model, and how its cases ended", chart, cap)


# ---------------------------------------------------------------------------------------
# skillbench/ZEN.md

ZEN = "skillbench/ZEN.md"


def zen_reach(repo):
    text = page(repo, ZEN)
    m = md_number(text, r"listed (\d+) \| probed (\d+) \| reachable (\d+) \| HTTP 500 on (\d+)",
                  "the listed/probed/reachable line")
    listed, probed, reachable, http500 = (int(g) for g in m.groups())
    e = md_number(text, r"(\w+) of the (\w+) returned `null` or empty\s+`content`",
                  "the empty-content sentence")
    empty, of = word_number(e.group(1)), word_number(e.group(2))
    if of != reachable:
        raise ValueError(f"ZEN.md says {empty} of {of} returned no content, but {reachable} "
                         "reachable")
    return {"listed": listed, "probed": probed, "reachable": reachable, "http500": http500,
            "empty": empty}


@register("zen-reachability")
def fig_reachability(ctx):
    r = zen_reach(ctx.repo)
    rows = [("listed by GET /models", r["listed"]),
            ("probed", r["probed"]),
            ("bare HTTP 500", r["http500"], None, FAIL),
            ("reachable", r["reachable"], None, PASS),
            ("reachable, content empty", r["empty"], None, FAIL)]
    chart = svg.hbar(ctx.name, rows, "Gateway models by what a probe got back")
    cap = (f"Parsed from this page at build time. Of {r['probed']} models probed, "
           f"{r['http500']} answered with a bare HTTP 500 and {r['reachable']} were reachable. "
           f"{r['empty']} of the reachable models put the answer in `message.reasoning` and left "
           "`content` empty on a short prompt.")
    return svg.figure(ctx.name, "What one key reaches, and what comes back", chart, cap)


def zen_options(repo):
    text = page(repo, ZEN)
    asked = int(md_number(text, r"`options\.num_predict = (\d+)`", "num_predict").group(1))
    rows = md_table(text, ["server", "completion tokens returned"])
    return asked, [(r["server"], int(r["completion tokens returned"].replace(",", "")))
                   for r in rows]


@register("zen-options-ignored")
def fig_options(ctx):
    asked, rows = zen_options(ctx.repo)
    data = [("asked for, options.num_predict", asked)]
    data += [(f"returned by {s}", n) for s, n in rows]
    chart = svg.hbar(ctx.name, data, "Completion tokens asked for and returned")
    cap = (f"Both servers ignored a cap of {asked} sent inside `options`, because the "
           "OpenAI-compatible `/v1` endpoint does not read that object. Values are parsed from "
           "the table on this page at build time.")
    return svg.figure(ctx.name, "options{} never reached either server", chart, cap)


def zen_case_tokens(repo):
    rows = md_table(page(repo, ZEN), ["variant", "input", "output"])
    return [(r["variant"], int(r["input"].replace(",", "")), int(r["output"].replace(",", "")))
            for r in rows]


@register("zen-case-tokens")
def fig_case_tokens(ctx):
    rows = {v: (i, o) for v, i, o in zen_case_tokens(ctx.repo)}
    if set(rows) != {"none", "skill:omarchy"}:
        raise ValueError(f"ZEN.md token table has variants {sorted(rows)}")
    bare, skill = rows["none"], rows["skill:omarchy"]
    top = max(bare + skill)
    groups = [("input tokens per case", [bare[0], skill[0]]),
              ("output tokens per case", [bare[1], skill[1]])]
    chart = svg.paired_bars(ctx.name, groups, [("none", svg.BARE), ("skill:omarchy", svg.SKILL)],
                            "Mean tokens per local chat-lane case, by variant", max_value=top)
    cap = (f"With the skill a case reads {skill[0]:,} input tokens against {bare[0]:,} and writes "
           f"{skill[1]:,} output tokens against {bare[1]:,}. Parsed from the table on this page at build "
           "time. `estimate_cost.py` pins the same means.")
    return svg.figure(ctx.name, "The skill costs input and saves output", chart, cap)


def zen_costs(repo):
    rows = md_table(page(repo, ZEN), ["scope", "cost"])
    out = []
    for r in rows:
        m = re.fullmatch(r"\$([\d,]+\.\d\d)", r["cost"])
        if not m:
            raise ValueError(f"cost {r['cost']!r} is not a dollar amount")
        out.append((r["scope"], float(m.group(1).replace(",", "")), r["cost"]))
    return out


@register("zen-run-cost")
def fig_run_cost(ctx):
    rows = zen_costs(ctx.repo)
    chart = svg.hbar(ctx.name, [(s, v, t) for s, v, t in rows],
                     "Estimated cost of one 2-task bench at 31 repeats")
    cap = ("The estimate for 124 cases, two variants at 31 repeats, with output tripled to allow "
           "for reasoning traces. Parsed from the table on this page at build time.")
    return svg.figure(ctx.name, "What one bench at full power costs", chart, cap)


def _annotated_path(name, stages, title):
    """A vertical request path with numbered failure notes beside the stage they hit.

    `stages` is a list of (lines, [(number, line1, line2), ...]).
    """
    bx, bw = 0, 128
    nx = 150                     # badge centre is nx + 8
    tx = nx + 22
    room = svg.W - tx
    note_h, note_gap, box_h, gap = 30, 6, 38, 22
    body = [f'<defs><marker id="{esc(name)}-ah" viewBox="0 0 8 8" refX="7" refY="4" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0 0L8 4L0 8z" class="fig-arrowhead"/></marker></defs>']
    y, prev_bottom, descs = 0.0, None, []
    for lines, notes in stages:
        block = max(box_h, len(notes) * note_h + max(len(notes) - 1, 0) * note_gap)
        top = y + (block - box_h) / 2
        cy = top + box_h / 2
        if prev_bottom is not None:
            body.append(f'<line x1="{_n(bx + bw / 2)}" y1="{_n(prev_bottom)}" '
                        f'x2="{_n(bx + bw / 2)}" y2="{_n(top)}" class="fig-arrow" '
                        f'marker-end="url(#{esc(name)}-ah)"/>')
        body.append(f'<rect x="{_n(bx + .5)}" y="{_n(top + .5)}" width="{_n(bw - 1)}" '
                    f'height="{_n(box_h - 1)}" rx="6" class="fig-box"/>')
        lh = FONT + 3
        y0 = cy - lh * len(lines) / 2 + FONT - 1
        for i, ln in enumerate(lines):
            size = FONT if i == 0 else SMALL
            svg._fits(ln, size, bw - 10, "stage line")
            body.append(_text(bx + bw / 2, y0 + i * lh, ln, "fig-lab" if i == 0 else "fig-gut",
                              anchor="middle", size=None if i == 0 else SMALL))
        ny = y + (block - (len(notes) * note_h + max(len(notes) - 1, 0) * note_gap)) / 2
        for num, l1, l2 in notes:
            svg._fits(l1, FONT, room, "note")
            svg._fits(l2, SMALL, room, "note")
            ncy = ny + note_h / 2
            body.append(f'<line x1="{_n(bx + bw)}" y1="{_n(cy)}" x2="{_n(nx)}" y2="{_n(ncy)}" '
                        f'class="fig-grid"/>')
            body.append(f'<circle cx="{_n(nx + 8)}" cy="{_n(ncy)}" r="8" fill="none" '
                        f'stroke="{FAIL}" stroke-width="2"/>')
            body.append(_text(nx + 8, ncy + 3.8, str(num), "fig-lab", anchor="middle",
                              size=SMALL))
            body.append(_text(tx, ny + FONT, l1, "fig-lab"))
            body.append(_text(tx, ny + FONT + 14, l2, "fig-gut", size=SMALL))
            descs.append(f"{num}, at {lines[0]}: {l1}, {l2}")
            ny += note_h + note_gap
        prev_bottom = top + box_h
        y += block + gap
    height = y - gap
    desc = (title + ". Stages: " + ", then ".join(" ".join(s[0]) for s in stages)
            + ". Failure points: " + ". ".join(descs) + ".")
    return _svg(name, svg.W, height, title, desc, "".join(body))


@register("zen-request-path")
def fig_request_path(ctx):
    stages = [
        (("runner", "app/runner.py"), [
            (2, "options{} is ignored", "/v1 does not read it"),
            (3, "max_tokens is advisory", "a small cap truncates"),
            (5, "ids carry no tag", "no glm-5.2:latest"),
        ]),
        (("POST /zen/v1", "chat/completions"), [
            (6, "urllib agent gets 403", "httpx is unaffected"),
        ]),
        (("Zen gateway",), [
            (4, "unreachable: bare 500", "recorded as unavailable"),
        ]),
        (("response", "message"), [
            (1, "content can be empty", "answer in reasoning"),
        ]),
        (("runner grades", "_answer_of"), []),
    ]
    chart = _annotated_path(ctx.name, stages, "A chat-lane request to the gateway, and where "
                            "each of the six failures enters")
    cap = ("Each number matches one of the six sections below, placed at the step where it "
           "occurs. Sections 1 to 5 describe what the runner now does about each one. Section 6 "
           "affects a client that sends Python-urllib's default User-Agent. The runner uses httpx, "
           "which is unaffected.")
    return svg.figure(ctx.name, "Six silent failures on one request path", chart, cap)
