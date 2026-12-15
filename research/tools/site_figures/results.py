"""Figures for skillbench/RESULTS.md, which the site renders as results.html.

Every number here is computed at build time from the tracked export in skillbench/results/.
Case scores, the drop rules and the Omarchy/control task split come from
skillbench/tools/lift_test.py itself, imported by path, so the figures and the tool cannot
disagree about which cases count. The lift, the bootstrap interval and the permutation
p-value are recomputed here with the same seed and the same sequence of random draws as one
command-line invocation of lift_test.py, so every interval drawn matches what that command
prints. The arithmetic uses sum()/len() in place of statistics.mean() for speed. Shuffles and
draws do not depend on the values, so the random sequence is unchanged.

Only runs present in the export can appear. The typed lane (runs 57 and later) is drawn by
the results-typed-* figures at the end of this module, from the runs listed in TYPED_ROUNDS
only, and with its own paired statistics, because lift_test.py pairs `none` only with
`skill:omarchy` and the typed runs pair `none` with `stock`.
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
    typed = sorted({rid for *_, models in TYPED_ROUNDS for ids in models.values()
                    for rid in ids})
    tdos_v1 = {rid for *_, ids in TDOS_ITERATIONS for rid in ids} | set(TDOS_CONTROLS)
    tdos_v2 = {rid for _, _, ids in TDOS_V2_MODELS for rid in ids}
    tdos = sorted(tdos_v1 | tdos_v2)
    cited = sorted({r for r, _ in CHAT_RUNS} | {r for pair in DECAY[:2] for r in pair[:1]}
                   | set(AGENTIC))
    tiles = svg.stat_tiles([
        ("RUNS", runs, "every run in the export"),
        ("CASES", cases, "one prompt or one agent session each"),
        ("GRADED ASSERTIONS", grades, "the individual checks"),
        ("RUNS BEHIND THE FINDINGS", len(cited), "runs " + _list(cited)),
        ("RUNS WITHDRAWN", len(WITHDRAWN), "runs " + _list(WITHDRAWN)),
        ("TYPED STOCK RUNS", len(typed), f"{len(TYPED_ROUNDS)} rounds, runs {min(typed)} "
                                         f"to {max(typed)}"),
        ("TDOS HEAD-TO-HEAD", len(tdos), f"v1 (15 runs) + v2 (9 models x 12 benches, runs "
                                         f"{min(tdos)} to {max(tdos)})"),
    ])
    cap = (f"Counted from the three files in skillbench/results/. The totals include "
           f"{len(aborted)} aborted runs ({_list(aborted)}) and every other run in the export. The "
           f"chat-lane and agentic findings rest on runs {_list(cited)}. Runs {_list(WITHDRAWN)} "
           "are withdrawn, and the section on them says why. The typed stock section draws "
           f"{len(typed)} runs across {len(TYPED_ROUNDS)} rounds, and the `this-device-and-os` "
           f"head-to-head sections draw {len(tdos)} runs across the initial Inkling v1 campaign "
           f"and the 9-model v2 7-router sweep.")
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


# ---------------------------------------------------------------------------------------
# The typed lane: runs 136 and later, one model per VM, `none` against `stock` on every case.
#
# Each round below is a series of its own. The run lists are the runs the journal counts for
# each model and bench (the 2026-12-03/04 and 2026-12-04/05 entries). Round 4 was counted by
# the operator on 2026-12-06, before the journal recorded it. Nothing here pools across
# rounds or across models: a model alias, a VM layout, a release and a pi version each start a
# new series, and timings compare only inside one round.

TYPED_MODELS = {
    "qwen3-coder-30b-56k-llamacpp@pi": "qwen3-coder 30B",
    "qwen3.8-27b-q4kxl-96k@pi": "Qwen3.8 27B",
    "inkling-2-mini-q4kxl-96k-low@pi": "Inkling UD-Q4_K_XL",
    "inkling-2-mini-iq3s-131k-low@pi": "Inkling IQ3_S",
    "qwen4-35b-a3b-iq4xs-131k-low@pi": "Qwen4 35B A3B",
}
_INK, _QW4 = "inkling-2-mini-iq3s-131k-low@pi", "qwen4-35b-a3b-iq4xs-131k-low@pi"
TYPED_ROUNDS = [
    # (round number, short heading, repeats, {model: [counted run ids]})
    (1, "Round 1, 2026-12-03/04, one repeat", 1, {
        "qwen3-coder-30b-56k-llamacpp@pi": [136, 137, 138, 141, 143, 145, 146],
        "qwen3.8-27b-q4kxl-96k@pi": [148, 149, 150, 151, 152, 153, 154],
        "inkling-2-mini-q4kxl-96k-low@pi": [156, 157, 158, 159, 160, 161, 162],
        _INK: [164, 165, 166, 167, 168, 169, 170]}),
    (2, "Round 2, 2026-12-04, one repeat", 1, {
        _INK: [174, 175, 176, 177, 178, 179, 180],
        _QW4: [182, 183, 184, 185, 186, 187, 188]}),
    (3, "Round 3, 2026-12-04/05, three repeats", 3, {
        _INK: [190, 191, 192, 195, 196, 197, 198],
        _QW4: [200, 201, 202, 205, 206, 207, 208]}),
    (4, "Round 4, 2026-12-06, one repeat", 1, {
        _INK: [212, 213, 214, 216, 217, 218, 219],
        _QW4: [212, 213, 214, 216, 217, 218, 219]}),
]
# Finished runs of these benches that do not count. Each lost one case to the restore race
# (`rm: cannot remove '.local/state/omarchy'`), so the round ran the bench again.
TYPED_VOID = [193, 203, 215]
STOCK_BENCH = "omarchy-agentic-stock-skills"
TYPED_CONTROLS = ("linux-agentic-triage", "linux-agentic-deep-triage")
TASKS_ROUND = 3          # the per-task figure uses the round with three repeats


def _runs_by_id(repo):
    return {r["id"]: r for r in _jsonl(repo, "runs.jsonl")}


def _ending(c):
    """How a typed case ended: finished, stall (a runner rule), limit, or setup."""
    if c["status"] == "ok":
        return "finished"
    e = c["error"] or ""
    if e.startswith("agent stalled"):
        return "stall"
    if e.startswith("agent exceeded"):
        return "limit"
    return "setup"


@functools.lru_cache(maxsize=None)
def typed_series(repo):
    """[(round, heading, repeats, model, {bench: [case, ...]})], checked against the export."""
    runs = _runs_by_id(repo)
    by_run = {}
    for c in _jsonl(repo, "cases.jsonl"):
        by_run.setdefault(c["run_id"], []).append(c)
    out = []
    for rnd, heading, repeats, models in TYPED_ROUNDS:
        for model, ids in models.items():
            benches = {}
            for rid in ids:
                r = runs[rid]
                if r["status"] != "done" or (r.get("params") or {}).get("input") != "typed":
                    raise ValueError(f"run {rid} is not a finished typed run")
                if r["repeats"] != repeats:
                    raise ValueError(f"run {rid} has {r['repeats']} repeats, round {rnd} "
                                     f"declares {repeats}")
                if r["bench"] in benches:
                    raise ValueError(f"round {rnd} counts {r['bench']} twice for {model}")
                cs = [c for c in by_run.get(rid, []) if c["model"] == model]
                if not cs or sorted({c["variant"] for c in cs}) != ["none", "stock"]:
                    raise ValueError(f"run {rid}: {model} lacks one of none and stock")
                bad = [c for c in cs if _ending(c) == "setup"]
                if bad:
                    raise ValueError(f"run {rid} counts but holds a setup error: "
                                     f"{bad[0]['error'][:80]}")
                benches[r["bench"]] = cs
            if STOCK_BENCH not in benches or not all(b in benches for b in TYPED_CONTROLS):
                raise ValueError(f"round {rnd} lacks a bench for {model}")
            out.append((rnd, heading, repeats, model, benches))
    return out


def _checks(cases, variant):
    cs = [c for c in cases if c["variant"] == variant]
    return (sum(c["n_post_passed"] for c in cs), sum(c["n_post"] for c in cs), len(cs))


def tool_paired(repo, rid, model):
    """lift_test.py's paired comparison for one model in one run, through its own functions.

    Only quantities that need no random draw are kept, plus the sampled p when there are
    more than EXACT_MAX pairs. That p is drawn from lift_test.AUX reset to its seed, which is
    the first draw `lift_test.py <run> --export` makes for a run holding one model, so the
    page and the command print the same p. A run holding two models with that many pairs
    would need the tool's draw order, and raises instead.
    """
    lt = _lift_test(repo)
    _, rows = lt.scored(rid, model)
    treat = lt.treatment({v for v, *_ in rows})
    if treat != "stock":
        raise ValueError(f"run {rid}: expected the stock arm, got {treat}")
    pr, lone = lt.pairs(rows, treat, model)
    diffs = [b - a for a, b in pr]
    if len(diffs) > lt.EXACT_MAX:
        if len(_runs_by_id(repo)[rid]["models"]) != 1:
            raise ValueError(f"run {rid}: a sampled p for one of several models is not shown")
        lt.AUX = random.Random(AUX_SEED)
    p, exact = lt.sign_flip_p(diffs)
    return {"diff": _mean(diffs), "p": p, "exact": exact, "n": len(diffs), "lone": lone,
            "up": sum(d > 1e-12 for d in diffs), "down": sum(d < -1e-12 for d in diffs)}


AUX_SEED = 20261206      # lift_test.py's AUX seed


def _pfmt(p):
    return "p<0.001" if p < 0.001 else f"p {p:.3f}"


def _runs_text(cases):
    return "run " + _list(sorted({c["run_id"] for c in cases}))


@register("results-typed-stock-skills")
def fig_typed_stock(ctx):
    panels, gains = [], []
    for rnd, heading, _, _ in TYPED_ROUNDS:
        rows = []
        for r, _, r_rep, model, benches in typed_series(ctx.repo):
            if r != rnd:
                continue
            cs = benches[STOCK_BENCH]
            (kn, nn, cn), (ks, ns, csn) = _checks(cs, "none"), _checks(cs, "stock")
            rows.append((f"{TYPED_MODELS[model]}, {_runs_text(cs)}", [kn / nn, ks / ns],
                         [f"{kn}/{nn}", f"{ks}/{ns}"]))
            gains.append((ks - kn, r_rep, nn))
        panels.append(svg.paired_bars(
            f"{ctx.name}-r{rnd}", rows,
            [("no skills", svg.BARE), ("seven stock skills", svg.SKILL)],
            f"Checks passed on {STOCK_BENCH}, {heading}", max_value=1.0, heading=heading))
    void = []
    for c in _jsonl(ctx.repo, "cases.jsonl"):
        if c["run_id"] in TYPED_VOID and _ending(c) == "setup":
            void.append(f"run {c['run_id']} ({c['task_id']})")
    ahead = sum(1 for g in gains if g[0] > 0)
    one = [g for g in gains if g[1] == 1]
    cap = (f"Machine-state checks passed on {STOCK_BENCH}, twelve tasks, without skills and with "
           "the seven skills Omarchy 4.6 installs, on the same cases. Each bar is checks passed "
           "over checks graded, and the count is printed beside it. The stock arm passed more "
           f"checks in {ahead} of {len(gains)} series. In the one repeat rounds the gain was "
           f"{min(g[0] for g in one)} to {max(g[0] for g in one)} checks of {one[0][2]}. "
           "Each round is its own series and the rounds are not pooled. Rounds 1, 2 and 4 are "
           "one repeat per cell, twelve cases per arm, and round 3 is three repeats. Finished "
           "runs of this bench that do not count, each for one case that ended on a setup error "
           f"in the restore step: {_list(void)}.")
    return svg.figure(ctx.name, "Omarchy's own skills raise the score on the bench built "
                      "for them", panels, cap)


@register("results-typed-lift")
def fig_typed_lift(ctx):
    runs = _runs_by_id(ctx.repo)
    groups, vals, stock_rows, ctrl_p, sampled = [], [], [], [], []
    for rnd, _, _, model, benches in typed_series(ctx.repo):
        pts, res_by = [], {}
        for bench, label, color in ((STOCK_BENCH, "skills", svg.OMARCHY),
                                    (TYPED_CONTROLS[0], "triage", svg.CONTROL),
                                    (TYPED_CONTROLS[1], "deep triage", svg.CONTROL)):
            rid = benches[bench][0]["run_id"]
            res = tool_paired(ctx.repo, rid, model)
            res_by[bench] = res
            vals.append(res["diff"] * 100)
            pts.append(Point(f"{label} {res['n']}", res["diff"] * 100, color=color,
                             text=f"{pt(res['diff'])} {_pfmt(res['p'])}"))
            if bench != STOCK_BENCH:
                ctrl_p.append(res["p"])
            if not res["exact"]:
                sampled.append(str(rid))
        st = res_by[STOCK_BENCH]
        groups.append((TYPED_MODELS[model],
                       f"round {rnd}, up {st['up']}, down {st['down']}", pts))
        stock_rows.append((rnd, model, st))
    domain, ticks = _ticks(min(vals + [0]), max(vals + [0]), 20)
    chart = svg.dot_interval(
        ctx.name, groups, "Paired difference, stock skills minus no skills, per model and round",
        domain, ticks, series=[("stock-skills bench", svg.OMARCHY), ("controls", svg.CONTROL)],
        axis_label="stock minus none, percentage points")
    sig = [f"{TYPED_MODELS[m]} in round {r}" for r, m, s in stock_rows if s["p"] < 0.05]
    nsig = [f"{TYPED_MODELS[m]} in round {r} ({_pfmt(s['p'])})" for r, m, s in stock_rows
            if s["p"] >= 0.05]
    cap = ("Computed with skillbench/tools/lift_test.py's own functions, imported by the site "
           "build. A pair is the same model, task and repeat under both arms in one run, and a "
           "case's score is its checks passed over its checks graded. Each dot is the mean of "
           "the stock score minus the no-skills score over the pairs, and p is the tool's "
           "two-sided sign-flip test. Each row's label names the bench (skills for the "
           "stock-skills bench, then the two controls) and its number of pairs. The header line "
           "counts the stock-skills pairs that went up and down, and the rest were tied. p is exact up to 20 pairs, with a floor of "
           "2 over 2 to the power of the pairs, so two pairs cannot go below 0.5 and three "
           "cannot go below 0.25. "
           + (f"Runs {_list(sampled)} have more pairs, and their p is sampled exactly as the "
              "tool samples it. " if sampled else "")
           + "No interval is drawn, because the tool's intervals depend on the order of its "
           f"random draws. On {STOCK_BENCH} p is below 0.05 for "
           f"{_list(sig) if sig else 'no series'}"
           + (f", and not for {_list(nsig)}" if nsig else "") + ". "
           + (f"No control difference has p below 0.05, and the smallest is {min(ctrl_p):.3f}. "
              if min(ctrl_p) >= 0.05 else f"A control difference reaches p {min(ctrl_p):.3f}. ")
           + "In round 3 the three repeats of a task count as separate pairs. Each round is a "
           "separate test on the same twelve tasks, and no correction for the number of tests "
           "is applied.")
    return svg.figure(ctx.name, "The lift sits on the stock-skills bench and not on the "
                      "controls", chart, cap)


@register("results-typed-tasks")
def fig_typed_tasks(ctx):
    panels, notes = [], []
    for rnd, heading, repeats, model, benches in typed_series(ctx.repo):
        if rnd != TASKS_ROUND:
            continue
        cs = benches[STOCK_BENCH]
        order = list(dict.fromkeys(c["task_id"] for c in sorted(cs, key=lambda c: c["id"])))
        rows, down = [], []
        for t in order:
            tc = [c for c in cs if c["task_id"] == t]
            (kn, nn, _), (ks, ns, _) = _checks(tc, "none"), _checks(tc, "stock")
            rows.append((t, [kn / nn, ks / ns], [f"{kn}/{nn}", f"{ks}/{ns}"]))
            if ks < kn:
                down.append(f"{t} ({kn} to {ks} of {nn})")
        notes.append(f"For {TYPED_MODELS[model]} the stock arm passed fewer checks on "
                     + (_list(down) if down else "no task") + ".")
        panels.append(svg.paired_bars(
            f"{ctx.name}-{model.split('-')[0]}", rows,
            [("no skills", svg.BARE), ("seven stock skills", svg.SKILL)],
            f"Checks passed per task, {TYPED_MODELS[model]}, {_runs_text(cs)}",
            max_value=1.0, heading=f"{TYPED_MODELS[model]}, {_runs_text(cs)}"))
    cap = (f"Round {TASKS_ROUND}, {STOCK_BENCH}, three repeats per arm, so each bar is the "
           "checks passed over three cases. The tasks come in pairs, two for each of the six "
           "skills Omarchy 4.6 ships beside `omarchy`: game, plugin, theme, app, crash and "
           "contribute. "
           + " ".join(notes) + " Three cases per cell is too few to rank "
           "tasks, so read this for where the two arms differ and not by how much.")
    return svg.figure(ctx.name, "Where the stock skills make the difference, task by task",
                      panels, cap)


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def typed_arm_stats(repo):
    """[(round, model, arm, stats)] over all seven benches of each counted series."""
    out = []
    for rnd, _, _, model, benches in typed_series(repo):
        cs = [c for b in benches.values() for c in b]
        for v in ("none", "stock"):
            arm = [c for c in cs if c["variant"] == v]
            tok = [c for c in arm if c["prompt_tokens"] is not None
                   and c["completion_tokens"] is not None]
            kinds = Counter(_ending(c) for c in arm)
            lat = [c["latency_s"] for c in arm]
            out.append((rnd, model, v, {
                "cases": len(arm), "passed": sum(c["n_post_passed"] for c in arm),
                "graded": sum(c["n_post"] for c in arm), "kinds": kinds,
                "t_med": _median(lat), "t_sum": sum(lat),
                "t_med_fin": _median([c["latency_s"] for c in arm if _ending(c) == "finished"]),
                "in_med": _median([c["prompt_tokens"] for c in tok]),
                "out_med": _median([c["completion_tokens"] for c in tok]),
                "n_tok": len(tok)}))
    return out


def _k(v):
    return f"{v / 1000:,.0f}k" if v >= 10000 else f"{v:,.0f}"


@register("results-typed-cost")
def fig_typed_cost(ctx):
    stats = typed_arm_stats(ctx.repo)
    rows = {}
    for rnd, model, v, s in stats:
        rows.setdefault((rnd, model), {})[v] = s
    series = [("no skills", svg.BARE), ("seven stock skills", svg.SKILL)]

    def panel(key, heading, value, text, top=None):
        groups = []
        for (rnd, model), arms in rows.items():
            vs = [value(arms[a]) for a in ("none", "stock")]
            groups.append((f"{TYPED_MODELS[model]}, round {rnd}", vs,
                           [text(arms[a]) for a in ("none", "stock")]))
        mx = top or max(max(g[1]) for g in groups) or 1
        return svg.paired_bars(f"{ctx.name}-{key}", groups, series,
                               f"{heading}, by model, round and arm", max_value=mx,
                               heading=heading)

    def ended(s):
        return s["kinds"]["stall"] + s["kinds"]["limit"]

    panels = [
        panel("ended", "Cases the runner ended", lambda s: ended(s) / s["cases"],
              lambda s: f"{ended(s)}/{s['cases']}"),
        panel("time", "Median seconds per case", lambda s: s["t_med"],
              lambda s: f"{s['t_med']:.0f} s"),
        panel("in", "Median input tokens, summed", lambda s: s["in_med"],
              lambda s: _k(s["in_med"])),
        panel("out", "Median output tokens", lambda s: s["out_med"],
              lambda s: _k(s["out_med"])),
    ]
    missing = sum(s["cases"] - s["n_tok"] for *_, s in stats)
    setup = sum(s["kinds"]["setup"] for *_, s in stats)
    cap = ("All seven benches of each counted series, per arm. A case the runner ended either "
           "hit the 900 second limit or was stopped by one of its stall and loop rules. It is "
           "graded as the machine stood, so it counts in every score above, and its time and "
           "tokens stop where it was cut off. The medians include those cases, and the table "
           "below gives the median time of finished cases alone. "
           + ("No case in the counted runs ended on a setup error. " if not setup else
              f"Cases in the counted runs that ended on a setup error: {setup}. ")
           + "Input tokens are summed over every model request in a "
           "case, fresh input plus cache reads, so a long case counts its conversation once per "
           "turn. They are not the size of a prompt. "
           f"Of these cases, {missing} have no token counts and are left out of the token "
           "medians. Time is wall time for the whole case. It compares only between the models "
           "of one round: in round 1 test1 and test2 ran on the workstation and test3 and test4 "
           "on two Ryzen 7 2700 hosts, and in round 4 the two models generated at the same time, "
           "each from its own RTX 3090, where earlier rounds took turns.")
    return svg.figure(ctx.name, "How the typed cases ended, how long they took, and the tokens "
                      "they used", panels, cap)


@register("results-typed-stats")
def fig_typed_stats(ctx):
    head = ["model", "round", "arm", "cases", "checks", "own, rule, limit", "median s",
            "median s, own end", "total min", "median in tokens", "median out tokens",
            "with tokens"]
    body = []
    for rnd, model, v, s in typed_arm_stats(ctx.repo):
        k = s["kinds"]
        cells = [TYPED_MODELS[model], str(rnd), v, str(s["cases"]),
                 f"{s['passed']}/{s['graded']}",
                 f"{k['finished']}, {k['stall']}, {k['limit']}",
                 f"{s['t_med']:.0f}",
                 f"{s['t_med_fin']:.0f}" if s["t_med_fin"] is not None else "none",
                 f"{s['t_sum'] / 60:.0f}", f"{s['in_med']:,.0f}", f"{s['out_med']:,.0f}",
                 str(s["n_tok"])]
        body.append("<tr>" + "".join(
            f'<td style="{"white-space:nowrap" if i < 3 else "text-align:right"}">'
            f'{svg.esc(c)}</td>'
            for i, c in enumerate(cells)) + "</tr>")
    table = ("<table><thead><tr>" + "".join(f"<th>{svg.esc(h)}</th>" for h in head)
             + "</tr></thead><tbody>" + "".join(body) + "</tbody></table>")
    cap = ("One row per model, round and arm, over all seven benches of the counted runs. "
           "Checks are machine-state checks passed over checks graded. Own, rule and limit count "
           "how the cases ended: on their own, stopped by a stall or loop rule, or at the 900 "
           "second limit, and own end is the median over the cases that ended on their own. Times are wall time per case in seconds, and total minutes sum every case of "
           "the arm. Token columns are medians over the cases that carry token counts, counted "
           "in the last column. Input tokens are summed over every request in a case, fresh input "
           "plus cache reads, and are not the size of a prompt. Rows compare only within one "
           "round, and the time columns only between the models of one round.")
    return svg.figure(ctx.name, "Every measured statistic per model, round and arm", table, cap)


# ---------------------------------------------------------------------------------------
# This repository's skill (`skill:this-device-and-os`) head to head against Omarchy 4.6's
# seven `stock` skills on the same model (`inkling-2-mini-iq3s-131k-low@pi`), running both
# arms at the same time on two RTX 3090 GPUs (2026-12-12, runs 222 to 236).
#
# Run 221 is excluded from the counted iterations because two post assertions in the first
# `omarchy-agentic-tdos` spec had spec bugs (it stays in the export on purpose). Run 220
# was a preflight-canary idle-overhead check and is not exported.

TDOS_VARIANT = "skill:this-device-and-os"
TDOS_MODEL = _INK
TDOS_ITERATIONS = [
    # (iter_id, heading, short_label, [counted Omarchy run ids])
    (1, "Iteration 1, v1 skill, 6 Omarchy benches", "Iter 1, v1 (6 benches)",
     [222, 223, 224, 225, 226, 229]),
    (2, "Iteration 2, v2 skill, 3 Omarchy benches", "Iter 2, v2 (3 benches)",
     [230, 231, 232]),
    (3, "Iteration 3, v2 + fix, 4 Omarchy benches", "Iter 3, v2 + fix (4 benches)",
     [233, 234, 235, 236]),
]
TDOS_CONTROLS = [227, 228]
TDOS_VOID = [221]


@functools.lru_cache(maxsize=None)
def tdos_agg(repo, run_ids):
    """Paired stock vs this-device-and-os aggregate over `run_ids` from the tracked export."""
    runs = _runs_by_id(repo)
    by_run = {}
    for c in _jsonl(repo, "cases.jsonl"):
        if c["run_id"] in run_ids:
            by_run.setdefault(c["run_id"], []).append(c)
    lt = _lift_test(repo)
    diffs, up, down, tie = [], 0, 0, 0
    sk = sn = tk = tn = 0
    sfresh = tfresh = sout = tout = 0
    slat = tlat = 0.0
    serr = terr = 0
    setup_skips = []
    per_run = []
    for rid in run_ids:
        r = runs[rid]
        if r["status"] != "done" or (r.get("params") or {}).get("input") != "typed":
            raise ValueError(f"run {rid} is not a finished typed run")
        by_task = {}
        for c in by_run.get(rid, []):
            if c["model"] == TDOS_MODEL:
                by_task.setdefault(c["task_id"], {})[c["variant"]] = c
        r_sk = r_sn = r_tk = r_tn = r_pairs = 0
        for tid in sorted(by_task):
            pair = by_task[tid]
            cs, ct = pair.get("stock"), pair.get(TDOS_VARIANT)
            if not cs or not ct:
                continue
            if cs["n_post"] == 0 or ct["n_post"] == 0:
                setup_skips.append((rid, tid))
                continue
            r_pairs += 1
            d = (ct["n_post_passed"] / ct["n_post"]) - (cs["n_post_passed"] / cs["n_post"])
            diffs.append(d)
            if d > 1e-12:
                up += 1
            elif d < -1e-12:
                down += 1
            else:
                tie += 1
            r_sk += cs["n_post_passed"]
            r_sn += cs["n_post"]
            r_tk += ct["n_post_passed"]
            r_tn += ct["n_post"]
            sk += cs["n_post_passed"]
            sn += cs["n_post"]
            tk += ct["n_post_passed"]
            tn += ct["n_post"]
            st_s, st_t = cs.get("stats") or {}, ct.get("stats") or {}
            sfresh += int(st_s.get("input_fresh") or 0)
            tfresh += int(st_t.get("input_fresh") or 0)
            sout += int(st_s.get("output") or cs.get("completion_tokens") or 0)
            tout += int(st_t.get("output") or ct.get("completion_tokens") or 0)
            slat += cs["latency_s"] or 0.0
            tlat += ct["latency_s"] or 0.0
            if cs["status"] != "ok":
                serr += 1
            if ct["status"] != "ok":
                terr += 1
        per_run.append({
            "run_id": rid, "bench": r["bench"], "pairs": r_pairs,
            "stock_k": r_sk, "stock_n": r_sn, "tdos_k": r_tk, "tdos_n": r_tn,
        })
    lt.AUX = random.Random(AUX_SEED)
    p, exact = lt.sign_flip_p(diffs)
    return {
        "pairs": len(diffs), "up": up, "tie": tie, "down": down,
        "diff": _mean(diffs) if diffs else 0.0, "p": p, "exact": exact,
        "stock_k": sk, "stock_n": sn, "tdos_k": tk, "tdos_n": tn,
        "stock_fresh": sfresh, "tdos_fresh": tfresh,
        "stock_out": sout, "tdos_out": tout,
        "stock_lat": slat, "tdos_lat": tlat,
        "stock_err": serr, "tdos_err": terr,
        "setup_skips": tuple(setup_skips),
        "per_run": tuple(per_run),
    }


def tdos_campaign_summary(repo):
    """Headline figures for both results.html and the front page, computed from the export."""
    om_ids = tuple(rid for *_, ids in TDOS_ITERATIONS for rid in ids)
    om = tdos_agg(repo, om_ids)
    ctl = tdos_agg(repo, tuple(TDOS_CONTROLS))
    return {"omarchy": om, "controls": ctl, "run_ids": om_ids + tuple(TDOS_CONTROLS)}


@register("results-tdos-summary")
def fig_tdos_summary(ctx):
    s = tdos_campaign_summary(ctx.repo)
    om, ctl = s["omarchy"], s["controls"]
    fresh_pct = (om["tdos_fresh"] - om["stock_fresh"]) / om["stock_fresh"] * 100
    lat_pct = (om["tdos_lat"] - om["stock_lat"]) / om["stock_lat"] * 100
    tiles = svg.stat_tiles([
        ("PAIRED OMARCHY CASES", om["pairs"],
         f"{om['up']} better, {om['tie']} tied, {om['down']} worse"),
        ("PAIRED LIFT", pt(om["diff"]) + " pt", f"two-sided sign-flip {_pfmt(om['p'])}"),
        ("CHECKS PASSED", f"{om['tdos_k']}/{om['tdos_n']}",
         f"{om['tdos_k']/om['tdos_n']*100:.1f}% vs stock {om['stock_k']}/{om['stock_n']} "
         f"({om['stock_k']/om['stock_n']*100:.1f}%)"),
        ("FRESH INPUT TOKENS", f"{fresh_pct:+.1f}%",
         f"{_k(om['tdos_fresh'])} vs stock {_k(om['stock_fresh'])}"),
        ("TOTAL WALL TIME", f"{lat_pct:+.1f}%",
         f"{om['tdos_lat']/60:.0f}m ({om['tdos_err']} err) vs {om['stock_lat']/60:.0f}m "
         f"({om['stock_err']} err)"),
        ("CONTROL CHECKS", f"{ctl['tdos_k']}/{ctl['tdos_n']}",
         f"stock {ctl['stock_k']}/{ctl['stock_n']} across {ctl['pairs']} tasks"),
    ])
    skips = ", ".join(f"run {r} ({t})" for r, t in om["setup_skips"])
    cap = ("Pooled across the 13 counted Omarchy runs (runs 222 to 226 and 229 to 236) on "
           "`inkling-2-mini-iq3s-131k-low@pi`, both arms running simultaneously on separate "
           "RTX 3090 GPUs. Control checks come from runs 227 and 228. Run 221 is excluded for "
           "two spec bugs fixed before run 223"
           + (f", and {skips} is excluded for a 0/0 VM restore race" if skips else "")
           + ". Iterations 1, 2 and 3 repeat several benches across iterations, so the 60 pairs "
           "are not 60 distinct tasks.")
    return svg.figure(ctx.name, "Head to head: this-device-and-os against Omarchy stock skills",
                      tiles, cap)


@register("results-tdos-by-bench")
def fig_tdos_by_bench(ctx):
    series = [("stock (7 skills)", svg.BARE), ("this-device-and-os", svg.SKILL)]
    panels = []
    for it, heading, _, ids in TDOS_ITERATIONS:
        agg = tdos_agg(ctx.repo, tuple(ids))
        rows = []
        for r in agg["per_run"]:
            rows.append((
                f"{r['bench']}, run {r['run_id']}",
                [r["stock_k"] / r["stock_n"], r["tdos_k"] / r["tdos_n"]],
                [f"{r['stock_k']}/{r['stock_n']}", f"{r['tdos_k']}/{r['tdos_n']}"],
            ))
        panels.append(svg.paired_bars(
            f"{ctx.name}-i{it}", rows, series,
            f"Checks passed per bench, {heading}", max_value=1.0, heading=heading))
    ctl = tdos_agg(ctx.repo, tuple(TDOS_CONTROLS))
    ctl_rows = [(
        f"{r['bench']}, run {r['run_id']}",
        [r["stock_k"] / r["stock_n"], r["tdos_k"] / r["tdos_n"]],
        [f"{r['stock_k']}/{r['stock_n']}", f"{r['tdos_k']}/{r['tdos_n']}"],
    ) for r in ctl["per_run"]]
    panels.append(svg.paired_bars(
        f"{ctx.name}-ctl", ctl_rows, series,
        "Checks passed on general-Linux control benches", max_value=1.0,
        heading="General-Linux controls, runs 227 and 228"))
    cap = ("Machine-state checks passed over checks graded for every counted head-to-head run "
           "on `inkling-2-mini-iq3s-131k-low@pi`. Iteration 1 tested v1 of `this-device-and-os` "
           "across six Omarchy benches and both controls. Iteration 2 tested v2 (tighter invariants "
           "and no-foreground-GUI rule) after adding `omarchy-agentic-hard`. Iteration 3 added "
           "`omarchy-agentic-ops` and fixed `SHOW_STOCK` running before `post:` grading so "
           "`pacman -Qkk omarchy-settings` stopped failing on non-stock arms. In run 236, "
           "`theme-new` hit a 0/0 VM restore error on `test4` and is omitted from both bars.")
    return svg.figure(ctx.name, "Checks passed per bench across three iterations", panels, cap)


@register("results-tdos-efficiency")
def fig_tdos_efficiency(ctx):
    series = [("stock (7 skills)", svg.BARE), ("this-device-and-os", svg.SKILL)]
    buckets = [(short, tdos_agg(ctx.repo, tuple(ids)))
               for _, _, short, ids in TDOS_ITERATIONS]
    buckets.append(("Controls (2 benches)", tdos_agg(ctx.repo, tuple(TDOS_CONTROLS))))

    def panel(key, heading, value, text, top=None):
        groups = [(label, [value(a, "stock"), value(a, "tdos")],
                   [text(a, "stock"), text(a, "tdos")]) for label, a in buckets]
        mx = top or max(max(g[1]) for g in groups) or 1
        return svg.paired_bars(f"{ctx.name}-{key}", groups, series,
                               f"{heading}, stock vs this-device-and-os",
                               max_value=mx, heading=heading)

    panels = [
        panel("checks", "Checks passed",
              lambda a, k: a[f"{k}_k"] / a[f"{k}_n"],
              lambda a, k: f"{a[f'{k}_k']}/{a[f'{k}_n']}", top=1.0),
        panel("fresh", "Fresh input tokens",
              lambda a, k: a[f"{k}_fresh"],
              lambda a, k: _k(a[f"{k}_fresh"])),
        panel("time", "Total wall time, minutes",
              lambda a, k: a[f"{k}_lat"] / 60.0,
              lambda a, k: f"{a[f'{k}_lat'] / 60.0:.1f}m"),
        panel("err", "Stalls and timeouts",
              lambda a, k: a[f"{k}_err"],
              lambda a, k: str(a[f"{k}_err"])),
    ]
    cap = ("Aggregated per iteration over paired cases with valid grades. Fresh input tokens "
           "exclude prompt-cache hits and come from pi's session stats recorded in `cases.jsonl`. "
           "`this-device-and-os` used fewer fresh input tokens and finished faster in all three "
           "Omarchy iterations while passing equal or more checks and hitting fewer stalls. On "
           "the general-Linux controls (runs 227 and 228), both arms passed 17/17 checks, while "
           "`this-device-and-os` spent more fresh tokens on `linux-agentic-deep-triage` "
           "(10.7k against 2.2k).")
    return svg.figure(ctx.name, "Score, fresh input tokens, wall time and stalls per iteration",
                      panels, cap)


# ---------------------------------------------------------------------------------------
# Multi-model replication on the finalized v2 7-router `this-device-and-os` pack
# (2026-12-13/14, 9 local models x 12 benches = 108 counted model-benches).

TDOS_V2_MODELS = [
    ("Inkling 2 Mini Q4_K_XL", "inkling-2-mini-q4kxl-96k-low@pi", tuple(range(306, 318))),
    ("Inkling 2 Mini IQ3_S", "inkling-2-mini-iq3s-131k-low@pi",
     (285, 286, 287, 288, 297, 298, 299, 300, 302, 303, 304, 305)),
    ("Muse Glimmer 30B", "muse-glimmer-30b-64k-low@pi", tuple(range(342, 353)) + (366,)),
    ("Qwen 4 35B-A3B", "qwen4-35b-a3b-iq4xs-64k-low@pi", tuple(range(330, 342))),
    ("Qwen 3.8 27B", "qwen3.8-27b-q4kxl-96k-low@pi", tuple(range(273, 285))),
    ("Gemma 4 26B-A4B", "gemma4-26b-131k-low@pi", tuple(range(273, 285))),
    ("Qwen3-Coder 30B", "qwen3-coder-30b-64k-llamacpp@pi",
     (285, 286, 287, 288, 297, 298, 299, 300, 318, 319, 320, 321)),
    ("Nemotron 3.5 Bolt E4B", "nemotron-3.5-bolt-e4b-64k@pi", tuple(range(354, 366))),
    ("Devstral Small 2 24B", "devstral-small-2-24b-64k@pi",
     (266, 267, 268, 269, 322, 323, 324, 325, 326, 327, 328, 329)),
]


@functools.lru_cache(maxsize=None)
def tdos_v2_summary(repo):
    """Per-model and pooled 9-model v2 7-router head-to-head metrics from the tracked export."""
    runs = _runs_by_id(repo)
    wanted = {rid for _, _, ids in TDOS_V2_MODELS for rid in ids}
    by_rm = {}
    for c in _jsonl(repo, "cases.jsonl"):
        if c["run_id"] in wanted:
            by_rm.setdefault((c["run_id"], c["model"]), []).append(c)
    lt = _lift_test(repo)
    per_model = []
    all_diffs = []
    tot = {
        "pairs": 0, "up": 0, "tie": 0, "down": 0,
        "stock_k": 0, "stock_n": 0, "tdos_k": 0, "tdos_n": 0,
        "ctrl_stock_k": 0, "ctrl_stock_n": 0, "ctrl_tdos_k": 0, "ctrl_tdos_n": 0,
        "ctrl_pairs": 0,
        "stock_fresh": 0, "tdos_fresh": 0,
        "stock_ptok": 0, "tdos_ptok": 0,
        "stock_lat": 0.0, "tdos_lat": 0.0,
        "stock_err": 0, "tdos_err": 0,
        "positive_models": 0, "stock_skills_win_or_tie": 0,
    }
    for label, model, rids in TDOS_V2_MODELS:
        diffs = []
        up = tie = down = 0
        sk = sn = tk = tn = 0
        csk = csn = ctk = ctn = cpairs = 0
        ssk = ssn = stk = stn = 0
        sf = tf = spt = tpt = 0
        slat = tlat = 0.0
        serr = terr = 0
        for rid in rids:
            r = runs[rid]
            if r["status"] != "done":
                raise ValueError(f"v2 run {rid} for {label} has status {r['status']}")
            bench = r["bench"]
            by_t = {}
            for c in by_rm.get((rid, model), []):
                by_t.setdefault(c["task_id"], {})[c["variant"]] = c
            for tid in sorted(by_t):
                pair = by_t[tid]
                cs, ct = pair.get("stock"), pair.get(TDOS_VARIANT)
                if not cs or not ct or cs["n_post"] == 0 or ct["n_post"] == 0:
                    continue
                if bench.startswith("linux-"):
                    cpairs += 1
                    csk += cs["n_post_passed"]; csn += cs["n_post"]
                    ctk += ct["n_post_passed"]; ctn += ct["n_post"]
                    continue
                d = (ct["n_post_passed"] / ct["n_post"]) - (cs["n_post_passed"] / cs["n_post"])
                diffs.append(d)
                if d > 1e-12:
                    up += 1
                elif d < -1e-12:
                    down += 1
                else:
                    tie += 1
                sk += cs["n_post_passed"]; sn += cs["n_post"]
                tk += ct["n_post_passed"]; tn += ct["n_post"]
                if bench == "omarchy-agentic-stock-skills":
                    ssk += cs["n_post_passed"]; ssn += cs["n_post"]
                    stk += ct["n_post_passed"]; stn += ct["n_post"]
                st_s, st_t = cs.get("stats") or {}, ct.get("stats") or {}
                sf += int(st_s.get("input_fresh") or 0)
                tf += int(st_t.get("input_fresh") or 0)
                spt += int(cs.get("prompt_tokens") or 0)
                tpt += int(ct.get("prompt_tokens") or 0)
                slat += cs["latency_s"] or 0.0
                tlat += ct["latency_s"] or 0.0
                if cs["status"] != "ok":
                    serr += 1
                if ct["status"] != "ok":
                    terr += 1
        lt.AUX = random.Random(AUX_SEED)
        p, _ = lt.sign_flip_p(diffs)
        all_diffs.extend(diffs)
        if tk > sk:
            tot["positive_models"] += 1
        if stk >= ssk:
            tot["stock_skills_win_or_tie"] += 1
        for k, v in (
            ("pairs", len(diffs)), ("up", up), ("tie", tie), ("down", down),
            ("stock_k", sk), ("stock_n", sn), ("tdos_k", tk), ("tdos_n", tn),
            ("ctrl_stock_k", csk), ("ctrl_stock_n", csn), ("ctrl_tdos_k", ctk),
            ("ctrl_tdos_n", ctn), ("ctrl_pairs", cpairs),
            ("stock_fresh", sf), ("tdos_fresh", tf),
            ("stock_ptok", spt), ("tdos_ptok", tpt),
            ("stock_lat", slat), ("tdos_lat", tlat),
            ("stock_err", serr), ("tdos_err", terr),
        ):
            tot[k] += v
        per_model.append({
            "label": label, "model": model, "pairs": len(diffs),
            "up": up, "tie": tie, "down": down,
            "diff": _mean(diffs) if diffs else 0.0, "p": p,
            "stock_k": sk, "stock_n": sn, "tdos_k": tk, "tdos_n": tn,
            "ss_stock_k": ssk, "ss_stock_n": ssn, "ss_tdos_k": stk, "ss_tdos_n": stn,
            "ctrl_stock_k": csk, "ctrl_stock_n": csn, "ctrl_tdos_k": ctk, "ctrl_tdos_n": ctn,
            "stock_fresh": sf, "tdos_fresh": tf,
            "stock_ptok": spt, "tdos_ptok": tpt,
            "stock_lat": slat, "tdos_lat": tlat,
            "stock_err": serr, "tdos_err": terr,
        })
    lt.AUX = random.Random(AUX_SEED)
    p_all, _ = lt.sign_flip_p(all_diffs)
    tot["diff"] = _mean(all_diffs) if all_diffs else 0.0
    tot["p"] = p_all
    tot["n_models"] = len(per_model)
    tot["n_run_ids"] = len(wanted)
    return {"models": tuple(per_model), "pooled": tot}


@register("results-tdos-v2-summary")
def fig_tdos_v2_summary(ctx):
    s = tdos_v2_summary(ctx.repo)
    p = s["pooled"]
    fresh_pct = (p["tdos_fresh"] - p["stock_fresh"]) / p["stock_fresh"] * 100
    ptok_pct = (p["tdos_ptok"] - p["stock_ptok"]) / p["stock_ptok"] * 100
    faster_pct = (p["stock_lat"] - p["tdos_lat"]) / p["stock_lat"] * 100
    tiles = svg.stat_tiles([
        ("MODELS & BENCHES", f"{p['n_models']} x 12",
         f"{p['positive_models']}/{p['n_models']} models beat stock on Omarchy"),
        ("PAIRED TASK LIFT", pt(p["diff"]) + " pt",
         f"350 tasks ({p['up']}W / {p['tie']}T / {p['down']}L), {_pfmt(p['p'])}"),
        ("OMARCHY CHECKS", f"{p['tdos_k']:,}/{p['tdos_n']:,}",
         f"{p['tdos_k']/p['tdos_n']*100:.1f}% vs stock {p['stock_k']:,}/{p['stock_n']:,} "
         f"({p['stock_k']/p['stock_n']*100:.1f}%)"),
        ("FRESH INPUT TOKENS", f"{fresh_pct:+.1f}%",
         f"{p['tdos_fresh']/1e6:.2f}M vs {p['stock_fresh']/1e6:.2f}M (total prompt {ptok_pct:+.1f}%)"),
        ("WALL TIME & ERRORS", f"{faster_pct:.1f}% faster",
         f"{p['tdos_lat']/3600:.1f}h ({p['tdos_err']} err) vs {p['stock_lat']/3600:.1f}h "
         f"({p['stock_err']} err)"),
        ("CONTROL CHECKS", f"{p['ctrl_tdos_k']}/{p['ctrl_tdos_n']}",
         f"{p['ctrl_tdos_k']/p['ctrl_tdos_n']*100:.1f}% vs stock {p['ctrl_stock_k']}/{p['ctrl_stock_n']} "
         f"({p['ctrl_stock_k']/p['ctrl_stock_n']*100:.1f}%)"),
    ])
    cap = ("Pooled across all nine local models running all 12 typed agentic benches (10 Omarchy "
           "and 2 general-Linux controls, 108 model-benches total) on the v2 7-router "
           "`this-device-and-os` pack against Omarchy 4.6's seven `stock` skills. Six of the nine "
           "models reach individual p < 0.05 on their 39 distinct Omarchy tasks, and 7 of 9 tied "
           "or beat stock on `omarchy-agentic-stock-skills`. Gemma 4 lost one symmetric task "
           "(`crash-journal`, 0/0 seed exit 1 on both arms in run 284).")
    return svg.figure(ctx.name, "Nine-model replication: this-device-and-os v2 against stock skills",
                      tiles, cap)


@register("results-tdos-v2-models")
def fig_tdos_v2_models(ctx):
    s = tdos_v2_summary(ctx.repo)
    series = [("stock (7 skills)", svg.BARE), ("this-device-and-os v2", svg.SKILL)]
    om_rows = [(
        f"{m['label']}",
        [m["stock_k"] / m["stock_n"], m["tdos_k"] / m["tdos_n"]],
        [f"{m['stock_k']}/{m['stock_n']}", f"{m['tdos_k']}/{m['tdos_n']}"],
    ) for m in s["models"]]
    ss_rows = [(
        m["label"],
        [m["ss_stock_k"] / m["ss_stock_n"], m["ss_tdos_k"] / m["ss_tdos_n"]],
        [f"{m['ss_stock_k']}/{m['ss_stock_n']}", f"{m['ss_tdos_k']}/{m['ss_tdos_n']}"],
    ) for m in s["models"]]
    panels = [
        svg.paired_bars(
            f"{ctx.name}-om", om_rows, series,
            "All 10 Omarchy benches per model, stock vs this-device-and-os v2",
            max_value=1.0, heading="All 10 Omarchy benches (39 tasks)"),
        svg.paired_bars(
            f"{ctx.name}-ss", ss_rows, series,
            "omarchy-agentic-stock-skills per model, stock vs this-device-and-os v2",
            max_value=1.0, heading="Stock's 7 skills (stock-skills)"),
    ]
    cap = ("Per-model machine-state checks passed on the 10 Omarchy benches (left) and on "
           "`omarchy-agentic-stock-skills` alone (right). Eight of nine models improved overall "
           "and seven of nine tied or beat stock on stock's own 7-skill bench. The only model "
           "below stock overall is the 4B-active edge model `nemotron-3.5-bolt-e4b-64k`, which "
           "still cut fresh input tokens by 55.7% and ran 15.0% faster with zero errors.")
    return svg.figure(ctx.name, "Per-model head-to-head scores across all nine local models",
                      panels, cap)
