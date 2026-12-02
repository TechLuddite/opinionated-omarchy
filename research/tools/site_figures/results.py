"""Figures for skillbench/RESULTS.md, which the site renders as results.html.

Every number here is computed at build time from the tracked export in skillbench/results/.
Case scores, the drop rules and the Omarchy/control task split come from
skillbench/tools/lift_test.py itself, imported by path, so the figures and the tool cannot
disagree about which cases count. The lift, the bootstrap interval and the permutation
p-value are recomputed here with the same seed and the same sequence of random draws as one
command-line invocation of lift_test.py, so every interval drawn matches what that command
prints. The arithmetic uses sum()/len() in place of statistics.mean() for speed. Shuffles and
draws do not depend on the values, so the random sequence is unchanged.

Only runs present in the export can appear. The typed-lane runs, 57 and later, are not
exported and are not drawn.
"""
import functools
import importlib.util
import json
import random
import re
from collections import Counter

from site_figures import register
from site_figures import svg
from site_figures.svg import Point, fmt

SEED = 20260902          # lift_test.py's seed
CHAT_RUNS = [(34, "nemotron-3.5-lightning-free"), (37, "deepseek-v4-flash"),
             (38, "qwen3.5-plus"), (38, "qwen3.6-plus")]
# Run 38 also held these three. RESULTS.md excludes them: a max_tokens cap truncated
# reasoning models before they answered, and the truncation was variant-correlated.
EXCLUDED = [(38, "minimax-m2.5"), (38, "minimax-m3"), (38, "deepseek-v4-pro")]
AGENTIC = (28, 31)               # the n=31 Omarchy bench and its control
DECAY = [(23, 24), (25, 26), (28, 31)]   # the same Omarchy bench at n = 3, 10, 31
WITHDRAWN = [43, 44, 45, 46]     # opencode refused tool calls outside $HOME
TOKENS_RUN = (37, "deepseek-v4-flash")


def _export(repo):
    return repo / "skillbench" / "results"


@functools.lru_cache(maxsize=None)
def _lift_test(repo):
    path = repo / "skillbench" / "tools" / "lift_test.py"
    spec = importlib.util.spec_from_file_location("_site_lift_test", path)
    mod = importlib.util.module_from_spec(spec)
    state = random.getstate()
    spec.loader.exec_module(mod)
    random.setstate(state)       # its import seeds the global generator, so undo that
    mod.USE_EXPORT = True
    return mod


@functools.lru_cache(maxsize=None)
def _jsonl(repo, name):
    with (_export(repo) / name).open(encoding="utf-8") as fh:
        return tuple(json.loads(line) for line in fh if line.strip())


def _mean(xs):
    return sum(xs) / len(xs)


class _Stats:
    """One lift_test.py invocation's random sequence, replayed."""

    def __init__(self, n_perm, n_boot):
        self.rng = random.Random(SEED)
        self.n_perm, self.n_boot = n_perm, n_boot

    def perm_p(self, a, b):
        obs = _mean(b) - _mean(a)
        pool, na = a + b, len(a)
        hits = 0
        for _ in range(self.n_perm):
            self.rng.shuffle(pool)
            if abs(_mean(pool[na:]) - _mean(pool[:na])) >= abs(obs) - 1e-12:
                hits += 1
        return obs, (hits + 1) / (self.n_perm + 1)

    def boot_ci(self, a, b):
        diffs = []
        for _ in range(self.n_boot):
            ra = [self.rng.choice(a) for _ in a]
            rb = [self.rng.choice(b) for _ in b]
            diffs.append(_mean(rb) - _mean(ra))
        diffs.sort()
        return diffs[int(.025 * self.n_boot)], diffs[int(.975 * self.n_boot) - 1]

    def line(self, none, skill):
        obs, p = self.perm_p(list(none), list(skill))
        lo, hi = self.boot_ci(none, skill)
        return {"bare": _mean(none), "skill": _mean(skill), "lift": obs, "lo": lo, "hi": hi,
                "p": p, "n_bare": len(none), "n_skill": len(skill)}


@functools.lru_cache(maxsize=None)
def invocation(repo, run_ids, model=None):
    """What `lift_test.py <run_ids...> [--model=] --export` prints, as data.

    Returns {run_id: {"bench", "overall", "omarchy"?, "control"?, "did"?}} and, for two
    runs, a top-level "did" and "did_p".
    """
    lt = _lift_test(repo)
    st = _Stats(lt.N_PERM, lt.N_BOOT)
    out, arms = {}, []
    for rid in run_ids:
        bench, by = lt.cases(rid, model)
        none, skill = by.get("none", []), by.get("skill:omarchy", [])
        if not none or not skill:
            raise ValueError(f"run {rid}: need both variants, got {sorted(by)}")
        res = {"bench": bench, "overall": st.line([x[1] for x in none], [x[1] for x in skill])}
        split = lt.SPLITS.get(bench)
        if split:
            for group, ids in split.items():
                a = [sc for t, sc in none if t in ids]
                b = [sc for t, sc in skill if t in ids]
                if a and b:
                    res[group] = st.line(a, b)
            if "omarchy" in res and "control" in res:
                res["did"] = res["omarchy"]["lift"] - res["control"]["lift"]
        out[rid] = res
        arms.append(([x[1] for x in none], [x[1] for x in skill], res["overall"]["lift"]))
    if len(arms) == 2:
        (an, ask, alift), (bn, bsk, blift) = arms
        did = alift - blift
        hits = 0
        for _ in range(st.n_perm):
            pa, pb = an + ask, bn + bsk
            st.rng.shuffle(pa)
            st.rng.shuffle(pb)
            da = _mean(pa[len(an):]) - _mean(pa[:len(an)])
            db = _mean(pb[len(bn):]) - _mean(pb[:len(bn)])
            if abs(da - db) >= abs(did) - 1e-12:
                hits += 1
        out["did"] = did
        out["did_p"] = (hits + 1) / (st.n_perm + 1)
    return out


def chat(repo, run_id, model):
    return invocation(repo, (run_id,), model)[run_id]


def pt(x, sign=True):
    """A fraction as percentage points at one decimal, as RESULTS.md prints them."""
    return fmt(x * 100, 1, sign=sign)


def p2(p):
    return f"{p:.2f}"


def _ticks(lo, hi, step=10):
    a = int((lo // step) * step)
    b = int(-((-hi) // step) * step)
    return (a, b), list(range(a, b + 1, step))


def _dropped(repo, run_id, model):
    """Cases lift_test.py leaves out, per arm, and the case total per arm."""
    lt = _lift_test(repo)
    _, by = lt.cases(run_id, model)
    total = Counter(c["variant"] for c in _jsonl(repo, "cases.jsonl")
                    if c["run_id"] == run_id and c["model"] == model)
    return {v: total[v] - len(by.get(v, [])) for v in ("none", "skill:omarchy")}, total


# ---------------------------------------------------------------------------------------

def totals(repo):
    return (len(_jsonl(repo, "runs.jsonl")), len(_jsonl(repo, "cases.jsonl")),
            len(_jsonl(repo, "grades.jsonl")))


_TOTALS = re.compile(r"\*\*([\d,]+) runs, ([\d,]+) cases, ([\d,]+) graded assertions\*\*")


@register("results-totals")
def fig_totals(ctx):
    runs, cases, grades = totals(ctx.repo)
    page = (ctx.repo / "skillbench" / "RESULTS.md").read_text(encoding="utf-8")
    m = _TOTALS.search(page)
    if m and tuple(int(g.replace(",", "")) for g in m.groups()) != (runs, cases, grades):
        raise ValueError(f"RESULTS.md states {m.group(0)} but skillbench/results/ holds "
                         f"{runs} runs, {cases} cases, {grades} assertions. "
                         "Re-run export_results.py and update RESULTS.md.")
    rows = _jsonl(ctx.repo, "runs.jsonl")
    aborted = [r["id"] for r in rows if r["status"] == "aborted"]
    cited = sorted({r for r, _ in CHAT_RUNS} | {r for pair in DECAY[:2] for r in pair[:1]}
                   | set(AGENTIC))
    tiles = svg.stat_tiles([
        ("RUNS", runs, "every run in the export"),
        ("CASES", cases, "one prompt or one agent session each"),
        ("GRADED ASSERTIONS", grades, "the individual checks"),
        ("RUNS BEHIND THE FINDINGS", len(cited), "runs " + _list(cited)),
        ("RUNS WITHDRAWN", len(WITHDRAWN), "runs " + _list(WITHDRAWN)),
    ])
    cap = (f"Counted from the three files in skillbench/results/. The totals include "
           f"{len(aborted)} aborted runs ({_list(aborted)}) and every other run in the export. The "
           f"findings below rest on runs {_list(cited)}. Runs {_list(WITHDRAWN)} are "
           "withdrawn, and the section on them says why.")
    return svg.figure(ctx.name, "What this page rests on", tiles, cap)


def _list(xs):
    xs = [str(x) for x in xs]
    if len(xs) <= 2:
        return " and ".join(xs)
    return ", ".join(xs[:-1]) + " and " + xs[-1]


@register("results-chat-lift")
def fig_chat_lift(ctx):
    groups, ends, desc_p = [], [], []
    for rid, model in CHAT_RUNS:
        r = chat(ctx.repo, rid, model)
        om, co = r["omarchy"], r["control"]
        ends += [om["lo"], om["hi"], co["lo"], co["hi"]]
        groups.append((model, f"difference {fmt(r['did'] * 100, 1, True)}", [
            Point("Omarchy", om["lift"] * 100, om["lo"] * 100, om["hi"] * 100,
                  svg.OMARCHY, pt(om["lift"])),
            Point("control", co["lift"] * 100, co["lo"] * 100, co["hi"] * 100,
                  svg.CONTROL, pt(co["lift"])),
        ]))
        desc_p.append((model, om, co))
    domain, ticks = _ticks(min(ends) * 100, max(ends) * 100)
    chart = svg.dot_interval(
        ctx.name, groups, "Chat lane lift per model, Omarchy tasks against control tasks",
        domain, ticks, series=[("Omarchy tasks", svg.OMARCHY), ("control tasks", svg.CONTROL)],
        axis_label="lift, percentage points")
    om_max = max(o["p"] for _, o, _ in desc_p)
    co_min = min(c["p"] for _, _, c in desc_p)
    om_sentence = ("Every Omarchy lift has a permutation p below 0.0001."
                   if om_max < 0.0001 else f"The largest Omarchy p is {om_max:.4f}.")
    co_sentence = (f"No control lift is significant. The smallest control p is {co_min:.3f}."
                   if co_min >= 0.05 else f"A control lift reaches p = {co_min:.3f}.")
    # The bootstrap interval and the permutation test can disagree near zero. Say so
    # wherever a non-significant control interval excludes zero.
    odd = [(m, c) for m, _, c in desc_p if c["p"] >= 0.05 and (c["hi"] < 0 or c["lo"] > 0)]
    odd_sentence = "".join(
        f" The {m} control interval, {pt(c['lo'])} to {pt(c['hi'])}, stops short of zero "
        f"while its permutation p is {c['p']:.3f}. Significance on this page is the "
        "permutation test." for m, c in odd)
    excl = []
    for rid, model in EXCLUDED:
        r = chat(ctx.repo, rid, model)
        excl.append(f"{model} {pt(r['omarchy']['lift'])} (difference "
                    f"{fmt(r['did'] * 100, 1, True)})")
    cap = ("Each dot is the mean case score with the skill minus the mean without it, on "
           "linux-desktop-gauntlet at 10 repeats. The whiskers span a bootstrap 95% interval "
           "over cases. The difference on each header line is the Omarchy lift minus the "
           f"control lift. {om_sentence} {co_sentence}{odd_sentence} Three further models "
           "from run 38 are excluded. A `max_tokens: 350` cap truncated these reasoning models "
           "before they answered, and the truncation was variant-correlated because the skill "
           f"shortens answers. With truncated cases dropped they read {_list(excl)} on Omarchy "
           "tasks. The journal has their contaminated figures.")
    return svg.figure(ctx.name, "The skill lifts Omarchy tasks and leaves the controls flat",
                      chart, cap)


@register("results-chat-scores")
def fig_chat_scores(ctx):
    panels, drops = [], []
    for group, heading, phrase in (("omarchy", "Omarchy tasks", "Omarchy tasks"),
                                   ("control", "Control tasks", "control tasks")):
        rows, lows, highs = [], [], []
        for rid, model in CHAT_RUNS:
            g = chat(ctx.repo, rid, model)[group]
            rows.append((model, [g["bare"], g["skill"]]))
            lows.append(g["bare"])
        panels.append(svg.paired_bars(
            f"{ctx.name}-{group}", rows, [("bare", svg.BARE), ("with skill", svg.SKILL)],
            f"Mean case score on {phrase}, bare and with the skill",
            max_value=1.0, fmt=lambda v: f"{v * 100:.1f}%", heading=heading))
        if group == "control":
            lo_c, hi_c = min(lows), max(lows)
        else:
            lo_o, hi_o = min(lows), max(lows)
    for rid, model in CHAT_RUNS:
        d, _ = _dropped(ctx.repo, rid, model)
        drops.append(f"{model} {d['none']}/{d['skill:omarchy']}")
    cap = (f"Bare, the models score {lo_o * 100:.1f}% to {hi_o * 100:.1f}% on the Omarchy tasks "
           f"and {lo_c * 100:.1f}% to {hi_c * 100:.1f}% on the controls, so the controls have "
           "less room to rise. The headroom comparison in the text answers that objection. "
           "Cases with no gradable answer are left out, as lift_test.py leaves them out. Out of "
           "100 cases per arm, the counts left out, bare/with skill, are " + _list(drops) + ".")
    return svg.figure(ctx.name, "Scores behind the lift", panels, cap)


@register("results-tokens")
def fig_tokens(ctx):
    rid, model = TOKENS_RUN
    by = {"none": [], "skill:omarchy": []}
    missing = Counter()
    for c in _jsonl(ctx.repo, "cases.jsonl"):
        if c["run_id"] == rid and c["model"] == model and c["variant"] in by:
            if c["completion_tokens"] is None:
                missing[c["variant"]] += 1
            else:
                by[c["variant"]].append(c["completion_tokens"])
    bare, skill = _mean(by["none"]), _mean(by["skill:omarchy"])
    chart = svg.hbar(ctx.name, [("bare", bare, f"{bare:,.0f}", svg.BARE),
                                ("with skill", skill, f"{skill:,.0f}", svg.SKILL)],
                     f"Mean output tokens per answer, {model}, run {rid}")
    cap = (f"Mean completion tokens per case on run {rid}, {model}, linux-desktop-gauntlet. "
           f"{missing['none']} bare cases and {missing['skill:omarchy']} cases with the skill "
           "ended without a token count and are left out. With the skill the mean is "
           f"{skill / bare * 100:.0f}% of the bare mean, so the lift does not come from longer "
           "answers.")
    return svg.figure(ctx.name, "With the skill, answers get shorter", chart, cap)


@register("results-agentic-null")
def fig_agentic_null(ctx):
    a, b = AGENTIC
    inv = invocation(ctx.repo, AGENTIC)
    om, co = inv[a]["overall"], inv[b]["overall"]
    ends = [om["lo"], om["hi"], co["lo"], co["hi"]]
    domain, ticks = _ticks(min(ends) * 100, max(ends) * 100, 5)
    rows = [
        Point("Omarchy", om["lift"] * 100, om["lo"] * 100, om["hi"] * 100, svg.OMARCHY,
              f"{pt(om['lift'])} p {p2(om['p'])}"),
        Point("control", co["lift"] * 100, co["lo"] * 100, co["hi"] * 100, svg.CONTROL,
              f"{pt(co['lift'])} p {p2(co['p'])}"),
    ]
    chart = svg.dot_interval(
        ctx.name, [("devstral-small-2:24b, n = 31",
                    f"difference {pt(inv['did'])}", rows)],
        "Agentic lane lift, Omarchy bench against its control", domain, ticks,
        series=[("Omarchy bench", svg.OMARCHY), ("control bench", svg.CONTROL)],
        axis_label="lift, percentage points")
    cap = (f"Run {a} is {inv[a]['bench']} and run {b} is {inv[b]['bench']}, "
           f"{om['n_bare']} cases per arm each. The whiskers span a bootstrap 95% interval "
           f"{'and both cross zero' if all(x['lo'] < 0 < x['hi'] for x in (om, co)) else 'per arm'}. "
           f"The difference in differences is {pt(inv['did'])} at "
           f"p = {p2(inv['did_p'])}, so the skill moves general-Linux triage as much as it "
           "moves the Omarchy task.")
    return svg.figure(ctx.name, "Left to act, the agent gains nothing Omarchy-specific",
                      chart, cap)


@register("results-agentic-decay")
def fig_agentic_decay(ctx):
    repeats = {r["id"]: r["repeats"] for r in _jsonl(ctx.repo, "runs.jsonl")}
    rows, ends, runs, ps = [], [], [], []
    for pair in DECAY:
        inv = invocation(ctx.repo, pair)
        o = inv[pair[0]]["overall"]
        n = repeats[pair[0]]
        ps.append(o["p"])
        ends += [o["lo"], o["hi"]]
        runs.append(str(pair[0]))
        rows.append(Point(f"n = {n}", o["lift"] * 100, o["lo"] * 100, o["hi"] * 100,
                          svg.OMARCHY, f"{pt(o['lift'])} p {p2(o['p'])}"))
    domain, ticks = _ticks(min(ends) * 100, max(ends) * 100)
    chart = svg.dot_interval(ctx.name, [("", "", rows)],
                             "Omarchy bench lift at three sample sizes", domain, ticks,
                             axis_label="lift, percentage points")
    first, last = rows[0], rows[-1]
    sig = ("no point was significant" if min(ps) >= 0.05
           else f"the smallest p was {min(ps):.3f}")
    cap = (f"The same bench and model at {_list([repeats[p[0]] for p in DECAY])} repeats, "
           f"runs {_list(runs)}. The estimate went from {first.text.split()[0]} to "
           f"{last.text.split()[0]} as the interval narrowed, and {sig}. Each interval is a "
           "bootstrap 95% interval over cases.")
    return svg.figure(ctx.name, "Small samples flattered the skill", chart, cap)


@register("results-withdrawn")
def fig_withdrawn(ctx):
    tally = {}
    for c in _jsonl(ctx.repo, "cases.jsonl"):
        if c["run_id"] in WITHDRAWN:
            k = (c["run_id"], c["task_id"])
            hit, n = tally.get(k, (0, 0))
            tally[k] = (hit + (1 if c.get("rejections") else 0), n + 1)
    controls = {r["id"] for r in _jsonl(ctx.repo, "runs.jsonl")
                if r["id"] in WITHDRAWN and r["bench"].startswith("linux-")}
    rows = []
    for (rid, task), (hit, n) in sorted(tally.items()):
        tag = f"run {rid}{' control' if rid in controls else ''}"
        rows.append((f"{tag}, {task}", hit / n * 100, f"{hit}/{n}"))
    inside = [f"{h} of {n} in run {r}" for (r, t), (h, n) in sorted(tally.items())
              if t == "idle-lock-not-hypridle"]
    chart = svg.hbar(ctx.name, rows, "Cases with a permission rejection, runs 43 to 46",
                     max_value=100)
    cap = ("Share of cases in which opencode refused at least one tool call, from the "
           "`rejections` column of results/cases.jsonl. The refusal recorded no error on the "
           "case. idle-lock-not-hypridle, the one task living inside $HOME, is drawn for "
           f"comparison at {_list(inside)}. These runs are withdrawn and no other figure on "
           "this page uses them.")
    return svg.figure(ctx.name, "Why runs 43 to 46 are withdrawn", chart, cap)
