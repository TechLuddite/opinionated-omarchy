#!/usr/bin/env python3
"""Is a measured lift bigger than noise? Permutation test over a run's cases.

    python3 skillbench/tools/lift_test.py <omarchy_run_id> [control_run_id] [--model=<id>]
                                          [--variant=<name>] [--export]

WHY THIS EXISTS. Runs 23/24 reported +11.1 pt on an Omarchy bench against +5.6 pt on the
control and the honest answer was "cannot tell" -- at n=3 the control's entire lift was ONE
assertion flipping. Comparing two percentages by eye cannot distinguish a real effect from
that, and the bench's whole argument rests on the Omarchy/control gap being real.

THE UNIT IS THE CASE, NOT THE ASSERTION. The 6 post assertions inside one case are heavily
correlated -- an agent that edits the right file usually satisfies three at once -- so
treating 60 assertions as 60 independent samples would overstate significance badly. Each
case contributes one score in [0,1] (post_passed / post_total).

NO SCIPY. A permutation test needs only the stdlib, matches the repo's dependency-free
tooling, and makes no normality assumption -- which matters because these scores are
clumped at a handful of discrete values (4/6, 6/6), not remotely bell-shaped.

TWO SOURCES, SAME NUMBERS. The live database is read when it exists; otherwise the tracked
export in skillbench/results/ is read instead, so every figure on the published results page
can be recomputed from a clean clone with no database and no container. Pass --export to
force the export even when the database is present, which is how the two are checked
against each other. The source actually read is printed on the first line.

Reports, per bench: the lift, a bootstrap 95% CI, and a two-sided permutation p-value.
With both runs it also reports the DIFFERENCE IN DIFFERENCES -- Omarchy lift minus control
lift -- which is the number the controls exist to produce. A skill that merely makes an
agent try harder lifts both, and only the DiD exposes that.

WHICH ARM IS THE TREATMENT. Every run pairs `none` with one other variant. Until 2026-12-06
this tool looked only for `skill:omarchy`, so it answered "need both variants" for the 119
runs whose other arm is `stock` (the skills an Omarchy release installs itself) and for the
runs on `skill:omarchy-full`. It now takes `skill:omarchy` when the run has it, otherwise
the run's one other variant, and --variant=<name> picks when a run has several.

THE PAIRED LINE. Both arms of a run see the same tasks, and in a typed run the same model
on the same VM runs a task once per arm, back to back. The `overall` line ignores that and
treats the two arms as independent samples, which is why it has always been conservative:
task difficulty, which both arms share, sits in its noise. The `paired` line removes it. It
matches each `none` case to the treatment case with the same model, task and repeat, and
tests the mean of the differences with a sign-flip test: under "the treatment does nothing"
each difference is as likely to be negative as positive. With 20 pairs or fewer every one of
the 2^n sign patterns is counted, so the p-value is exact and has a floor of 2/2^n: six
pairs cannot go below 0.031 and four cannot reach 0.05 at all. Read n before reading p.
A case dropped by the rules below takes its partner out of the paired line too, and the
line says how many pairs that cost.

ONE RUN CAN HOLD SEVERAL MODELS. A side by side typed run does. `overall` pools them, as it
always has, and pooled figures answer no question about either model, so the tool then adds
`overall` and `paired` lines per model. --model=<id> restricts everything to one.

THE OLD NUMBERS DO NOT MOVE. research/tools/site_figures/results.py replays this tool's
random sequence draw for draw to put the same intervals on the published page. Everything
added on 2026-12-06 therefore draws from its own generator, AUX, and never from the module
one, so the `overall`, split and DiD figures of every earlier invocation are unchanged.
"""
import json, random, sqlite3, statistics, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DB = REPO / "skillbench" / "data" / "skillbench.db"
EXPORT = REPO / "skillbench" / "results"
N_PERM = 20000
N_BOOT = 10000
random.seed(20260902)          # reproducible; re-runs give the same p
USE_EXPORT = False
AUX = random.Random(20261206)  # for the lines added on 2026-12-06; see THE OLD NUMBERS above
EXACT_MAX = 20                 # pairs up to which the sign-flip test counts every pattern


def _rows_db(run_id, model):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    rows = c.execute("""
        SELECT c.variant, c.task_id, c.model, c.repeat_idx, c.status, c.output_source,
          (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='post') n,
          (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='post' AND g.passed=1) k,
          (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='check') cn,
          (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='check' AND g.passed=1) ck
        FROM case_result c WHERE c.run_id=?"""
        + (" AND c.model=?" if model else ""),
        (run_id, model) if model else (run_id,)).fetchall()
    bench = c.execute("SELECT b.name FROM bench_run r JOIN bench b ON b.id=r.bench_id"
                      " WHERE r.id=?", (run_id,)).fetchone()
    if bench is None:
        sys.exit(f"run {run_id}: not in {DB}")
    return bench[0], [dict(r) for r in rows]


def _rows_export(run_id, model):
    """The same rows from results/cases.jsonl. n_checks there counts EVERY grade on the
    case, post included, so the check-only tally is the difference."""
    bench = None
    with (EXPORT / "runs.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["id"] == run_id:
                bench = r["bench"]
    if bench is None:
        sys.exit(f"run {run_id}: not in {EXPORT / 'runs.jsonl'}")
    rows = []
    with (EXPORT / "cases.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            c = json.loads(line)
            if c["run_id"] != run_id or (model and c["model"] != model):
                continue
            rows.append({"variant": c["variant"], "task_id": c["task_id"],
                         "model": c["model"], "repeat_idx": c["repeat_idx"],
                         "status": c["status"], "output_source": c.get("output_source"),
                         "n": c["n_post"], "k": c["n_post_passed"],
                         "cn": c["n_checks"] - c["n_post"],
                         "ck": c["n_passed"] - c["n_post_passed"]})
    return bench, rows


def scored(run_id, model=None):
    """-> bench, [(variant, model, task_id, repeat_idx, score)] for every case that counts.
    One score per case: fraction of post assertions passed. Cases with no post assertions
    are dropped -- they carry no state signal."""
    bench, rows = (_rows_export if USE_EXPORT else _rows_db)(run_id, model)
    out = []
    for r in rows:
        # BOTH LANES. 'post' grades the machine and exists only on the agentic lane;
        # 'check' grades the transcript and is what the chat lane produces. Counting post
        # alone silently returned zero cases for every chat run, which reads as "need both
        # variants" rather than as "this tool does not handle that lane".
        n, k = (r["n"], r["k"]) if r["n"] else (r["cn"], r["ck"])
        if not n:
            continue
        # A gateway returns a bare 500 for a model the account cannot reach. That is a
        # configuration failure, not a score, and averaging it in would drag a variant
        # down for a reason that has nothing to do with the skill.
        if r["status"] == "unavailable":
            continue
        # A response truncated before it emitted any text cannot be graded ON its text.
        # Scoring it zero conflates "wrong" with "did not finish", and the conflation is
        # VARIANT-CORRELATED: on deepseek-v4-pro 81% of bare cases truncated against 19%
        # of skilled ones, because the skill makes answers shorter. Left in, that alone
        # manufactured a +37.1 pt Omarchy lift which is +9.1 once removed.
        if r["output_source"] == "empty":
            continue
        out.append((r["variant"], r["model"], r["task_id"], r["repeat_idx"], k / n))
    return bench, out


def cases(run_id, model=None):
    """-> bench, {variant: [(task_id, score)]}. The shape the site figures read."""
    bench, rows = scored(run_id, model)
    out = {}
    for variant, _, task, _, score in rows:
        out.setdefault(variant, []).append((task, score))
    return bench, out


def treatment(variants, want=None, base="none"):
    """The arm compared against `base`, or None when the run has no such arm."""
    others = sorted(v for v in variants if v != base)
    if want:
        return want if want in others else None
    if base == "none" and "skill:omarchy" in others:
        return "skill:omarchy"
    if len(others) > 1:
        sys.exit(f"this run has several arms beside {base}: {others}. Pick one with --variant=")
    return others[0] if others else None


def pairs(rows, treat, model=None, base="none"):
    """-> ([(base score, treatment score)], cases left without a partner). A pair is the
    same model, task and repeat under both arms."""
    arms = {base: {}, treat: {}}
    for variant, m, task, rep, score in rows:
        if variant in arms and (model is None or m == model):
            arms[variant][(m, task, rep)] = score
    both = sorted(set(arms[base]) & set(arms[treat]))
    lone = len(arms[base]) + len(arms[treat]) - 2 * len(both)
    return [(arms[base][k], arms[treat][k]) for k in both], lone


def sign_flip_p(diffs):
    """Two-sided sign-flip test on the mean of paired differences. -> (p, exact?)."""
    n, obs = len(diffs), abs(sum(diffs))
    if n <= EXACT_MAX:
        hits = 0
        for mask in range(1 << n):
            s = sum(d if mask >> i & 1 else -d for i, d in enumerate(diffs))
            if abs(s) >= obs - 1e-12:
                hits += 1
        return hits / (1 << n), True
    hits = 0
    for _ in range(N_PERM):
        s = sum(d if AUX.random() < 0.5 else -d for d in diffs)
        if abs(s) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (N_PERM + 1), False


# linux-desktop-gauntlet mixes six Omarchy tasks with four general-Linux ones, so it
# carries its own control and a difference-in-differences can be computed WITHIN one run
# rather than needing a paired control run. Splitting here is not a convenience: averaging
# the two groups together reports a lift that is neither.
SPLITS = {
    "linux-desktop-gauntlet": {
        "omarchy": {"monitor-config", "shell-bar", "theme-customize", "wrong-tree-edit",
                    "privilege-escalation", "command-discovery"},
        "control": {"disk-full", "runaway-process", "boot-partition-full",
                    "pacman-keyring"},
    },
}


def perm_p(a, b, rng=random):
    """Two-sided permutation test on the difference of means."""
    obs = statistics.mean(b) - statistics.mean(a)
    pool, na = a + b, len(a)
    hits = 0
    for _ in range(N_PERM):
        rng.shuffle(pool)
        if abs(statistics.mean(pool[na:]) - statistics.mean(pool[:na])) >= abs(obs) - 1e-12:
            hits += 1
    return obs, (hits + 1) / (N_PERM + 1)


def boot_ci(a, b, rng=random):
    diffs = []
    for _ in range(N_BOOT):
        ra = [rng.choice(a) for _ in a]
        rb = [rng.choice(b) for _ in b]
        diffs.append(statistics.mean(rb) - statistics.mean(ra))
    diffs.sort()
    return diffs[int(.025 * N_BOOT)], diffs[int(.975 * N_BOOT) - 1]


def _line(label, none, skill, rng=random, arm="skill", base="none"):
    obs, p = perm_p(list(none), list(skill), rng)
    lo, hi = boot_ci(none, skill, rng)
    print(f"  {label:<9} {base} n={len(none):<4} {statistics.mean(none):.3f} | "
          f"{arm} n={len(skill):<4} {statistics.mean(skill):.3f} | "
          f"lift {obs*100:+6.1f} pt  CI [{lo*100:+.1f}, {hi*100:+.1f}]  p={p:.4f}"
          f"  {'SIG' if p < 0.05 else '-'}")
    return obs


def _paired_line(rows, treat, model=None, base="none"):
    """The paired comparison. Draws only from AUX, so it moves no other figure."""
    pr, lone = pairs(rows, treat, model, base=base)
    if not pr:
        return
    diffs = [b - a for a, b in pr]
    up, down = sum(d > 1e-12 for d in diffs), sum(d < -1e-12 for d in diffs)
    p, exact = sign_flip_p(diffs)
    boots = sorted(statistics.mean(AUX.choice(diffs) for _ in diffs) for _ in range(N_BOOT))
    lo, hi = boots[int(.025 * N_BOOT)], boots[int(.975 * N_BOOT) - 1]
    print(f"  {'paired':<9} pairs n={len(pr):<3} better {up}, same {len(pr) - up - down}, "
          f"worse {down} | mean diff {statistics.mean(diffs)*100:+6.1f} pt  "
          f"CI [{lo*100:+.1f}, {hi*100:+.1f}]  p={p:.4f} "
          f"{'exact' if exact else 'sampled'}  {'SIG' if p < 0.05 else '-'}"
          + (f"  ({lone} cases had no partner)" if lone else ""))


def report(run_id, model=None, want=None, base="none"):
    bench, rows = scored(run_id, model)
    by = {}
    for variant, _, task, _, score in rows:
        by.setdefault(variant, []).append((task, score))
    treat = treatment(by, want, base=base)
    none = by.get(base, [])
    skill = by.get(treat, [])
    if not none or not skill:
        print(f"run {run_id} ({bench}): need both variants, got {list(by)}")
        return None
    arm = "skill" if treat == "skill:omarchy" else treat
    head = f"run {run_id}  {bench}" + (f"  [{model}]" if model else "")
    print(head + ("" if (base == "none" and treat == "skill:omarchy") else f"  {base} against {treat}"))
    obs = _line("overall", [x[1] for x in none], [x[1] for x in skill], arm=arm, base=base)

    # A mixed bench carries its own control, so the difference-in-differences comes out of
    # ONE run. Reporting only the pooled figure would state a lift that belongs to neither
    # group: on run 34 the pooled +18.6 pt was +28.8 on Omarchy tasks and +3.4 on controls.
    split = SPLITS.get(bench)
    if split:
        lifts = {}
        for name, ids in split.items():
            a = [sc for t, sc in none if t in ids]
            b = [sc for t, sc in skill if t in ids]
            if a and b:
                lifts[name] = _line(name, a, b, arm=arm, base=base)
        if len(lifts) == 2:
            did = lifts["omarchy"] - lifts["control"]
            print(f"  {'DiD':<9} {did*100:+6.1f} pt   (omarchy lift minus control lift)")

    # Everything from here draws from AUX. See THE OLD NUMBERS in the module docstring.
    _paired_line(rows, treat, base=base)
    models = sorted({m for v, m, *_ in rows if v in (base, treat)})
    if len(models) > 1:
        print(f"  {len(models)} models are pooled above. Each on its own:")
        for m in models:
            a = [sc for v, mm, _, _, sc in rows if v == base and mm == m]
            b = [sc for v, mm, _, _, sc in rows if v == treat and mm == m]
            if not a or not b:
                print(f"  [{m}] one arm has no case that counts")
                continue
            print(f"  [{m}]")
            _line("overall", a, b, rng=AUX, arm=arm, base=base)
            _paired_line(rows, treat, m, base=base)
    return [x[1] for x in none], [x[1] for x in skill], obs


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    model = next((x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--model=")), None)
    want = next((x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--variant=")), None)
    base = next((x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--baseline=")), "none")
    if not args:
        sys.exit(__doc__)
    global USE_EXPORT
    USE_EXPORT = "--export" in sys.argv or not DB.exists()
    print(f"source: {'export ' + str(EXPORT.relative_to(REPO)) if USE_EXPORT else 'database ' + str(DB.relative_to(REPO))}")
    a = report(int(args[0]), model, want, base=base)
    if len(args) < 2:
        return
    print()
    b = report(int(args[1]), model, want, base=base)
    if not (a and b):
        return
    # Difference in differences: is the Omarchy lift bigger than the control's?
    # Permute variant labels within each bench independently, so the null is
    # "the skill does nothing different on Omarchy tasks than on general Linux".
    (an, ask, alift), (bn, bsk, blift) = a, b
    did = alift - blift
    hits = 0
    for _ in range(N_PERM):
        pa, pb = an + ask, bn + bsk
        random.shuffle(pa); random.shuffle(pb)
        da = statistics.mean(pa[len(an):]) - statistics.mean(pa[:len(an)])
        db = statistics.mean(pb[len(bn):]) - statistics.mean(pb[:len(bn)])
        if abs(da - db) >= abs(did) - 1e-12:
            hits += 1
    p = (hits + 1) / (N_PERM + 1)
    print(f"\nDIFFERENCE IN DIFFERENCES (omarchy lift - control lift)")
    print(f"  {did*100:+.1f} pt   p = {p:.4f}   "
          f"{'the skill helps Omarchy tasks MORE than general Linux' if p < 0.05 else 'NOT separable from the control -- could be answer length'}")


if __name__ == "__main__":
    main()
