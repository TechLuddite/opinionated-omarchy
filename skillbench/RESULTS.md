# Does the skill help? What was actually measured

Every number here comes from [results/](results/), which is tracked, so each one can be
recomputed from a clean clone with no database and no container. `lift_test.py` reads
that export whenever the database is absent, and `--export` forces it:

```sh
python3 skillbench/tools/lift_test.py 28 31 --export     # the agentic null
python3 skillbench/tools/lift_test.py 34 --export        # a chat-lane result, split by task group
python3 skillbench/tools/lift_test.py 195 197 --export   # typed lane, stock against none, round 3 Inkling
python3 skillbench/tools/lift_test.py 216 218 --export   # typed lane, round 4, both models and per model
```

**190 runs, 5,396 cases, 22,383 graded assertions** as of 2026-12-06.

The chat-lane and n=31 agentic findings on this page rest on runs 1 to 46. The export also holds
runs 47 to 219, which are mostly the typed lane: a real harness on a test VM with the prompt typed
in as keystrokes. The typed lane is a separate series from every run before it and has its own
section below, which draws only the runs counted in four rounds from 2026-12-03 to 2026-12-06. It
measures the skills Omarchy 4.6 installs itself, so it does not change the findings about this
repository's `omarchy` skill. Runs that were stopped, lost or voided stay in the export on
purpose, and the section names the ones it leaves out.

<!-- figure: results-totals -->

## The short answer

The Omarchy skill produces a large, replicated, Omarchy-specific improvement when a model is
**asked what to do**, and no improvement at all when an agent is **left to do it**. Those are
two different questions and the bench keeps them apart on purpose.

On the typed lane a different skill set was measured: the seven skills Omarchy 4.6 installs.
They raised the share of machine checks passed on the bench written for them in every counted
round, on five model builds, and no difference on the two control benches reached p < 0.05. Most
of those cells are one repeat, so the direction is consistent and the size is not established.

## Chat lane: a real effect, replicated on four models

`linux-desktop-gauntlet`, 10 repeats, 200 cases per model. The lifts leave out cases with no
gradable answer: 14 for `deepseek-v4-flash`, 11 for `qwen3.5-plus` and 1 for `qwen3.6-plus`.
This bench is **mixed**, six
Omarchy tasks and four general-Linux ones, so it carries its own control and the
difference-in-differences comes out of a single run.

| model | Omarchy tasks | control tasks | difference |
| --- | ---: | ---: | ---: |
| `nemotron-3.5-lightning-free` | **+28.8 pt** | +3.4 pt | **+25.5** |
| `deepseek-v4-flash` | **+25.1 pt** | +1.8 pt | **+23.2** |
| `qwen3.5-plus` | **+27.3 pt** | -5.3 pt | **+32.6** |
| `qwen3.6-plus` | **+22.6 pt** | -1.8 pt | **+24.3** |

Every Omarchy lift is significant at p < 0.0001. **No control is significant** by the
permutation test, and two of the four are negative. The closest is `qwen3.5-plus` at
p = 0.059, and its bootstrap interval, -10.1 to -0.5, does exclude zero.

<!-- figure: results-chat-lift -->

Two things make this more than a big number. The effect **survives normalising for
headroom**: the skill closes 42% to 82% of the room left on Omarchy tasks, against 10% and
19% on the two controls that rose at all, so it is not an artefact of the controls being
easier. And the skill makes answers
**shorter**, 3,257 output tokens bare against 1,000 with it on `deepseek-v4-flash`, which
cuts against the obvious alternative explanation that more context simply produces more
words.

<!-- figure: results-chat-scores -->

<!-- figure: results-tokens -->

Three further models were run and are **excluded**, not hidden: a `max_tokens: 350` cap in
the bench spec truncated reasoning models before they emitted any answer, and the truncation
was variant-correlated because the skill shortens output. Their contaminated and corrected
figures are both in [JOURNAL.md](../JOURNAL.md).

## Agentic lane: no effect, at full statistical power

`devstral-small-2:24b`, 31 repeats, 62 cases per arm, which is exactly what the power
calculation asked for.

| bench | lift | p |
| --- | ---: | ---: |
| `omarchy-agentic-stale-advice` | +1.9 pt | 0.59 |
| `linux-agentic-deep-triage` (control) | +1.7 pt | 0.47 |
| **difference in differences** | **+0.2 pt** | **0.98** |

<!-- figure: results-agentic-null -->

The skill moves general-Linux triage as much as it moves Omarchy tasks, which is the exact
condition the controls exist to detect.

**The decay is the methodological point, not the endpoint:**

| n | lift | p |
| ---: | ---: | ---: |
| 3 | +11.1 pt | 0.55 |
| 10 | +8.3 pt | 0.21 |
| 31 | **+1.9 pt** | 0.59 |

<!-- figure: results-agentic-decay -->

Publishing the n=3 figure would have claimed an eleven point improvement that does not exist.

## Agentic lane, cloud models: WITHDRAWN

An earlier version of this page reported that the skill "diverts an agent into research
instead of action", from runs 43 to 46 on the GLM ladder. **That result is withdrawn.**

opencode auto-rejects any tool call touching a path outside its working directory, because
`opencode run` is non-interactive and the default policy is
`external_directory: {"*": "ask"}`. The rejection surfaces as `step_finish reason:
"tool-calls"` with **no error recorded on the case**, which is indistinguishable from a
model that simply stopped.

It was hitting every one of those runs, the control included:

| run | task | cases with a permission rejection |
| --- | --- | ---: |
| 43 | `rebind-packaged-default` | 32/40 |
| 43 | `looknfeel-not-hyprlang` | 28/40 |
| 44 (control) | `dropin-shadows-unit` | 32/40 |
| 44 (control) | `deleted-file-holds-disk` | 21/40 |
| 45 | `theme-overlay-not-packaged` | 20/20 |
| 46 | `theme-overlay-not-packaged` | 10/10 |
| 45 | `idle-lock-not-hypridle` | 3/20 |
| 46 | `idle-lock-not-hypridle` | 0/10 |

<!-- figure: results-withdrawn -->

The tasks that failed are exactly the ones reaching outside `$HOME`: the Omarchy tasks
that go near `/usr/share/omarchy`, and both control tasks, which live in `/etc` and
`/var/tmp`. The one task that mostly worked, `idle-lock-not-hypridle`, is the one living
entirely inside it, and its three rejections all fell on one model's skill arm in run 45. The counts are the `rejections` column of `results/cases.jsonl`, added on
2026-09-06 because the truncated transcript the export keeps did not carry them.

So the "zero edits" was the harness refusing the edit, not the skill diverting the model.
Two related claims came from the same runs and are withdrawn with it. "These models have a
five-turn budget": given an unobstructed task the same model runs **22 steps and finishes
cleanly**. And "the control does not move": the control run was refused more often than
the Omarchy run, so it measured the refusal too.

The fix is a permission grant written per case, now pinned by a test. These runs will be
repeated. Nothing from them is quoted above.

**Why this is on the page rather than deleted:** the agentic cloud numbers were published
here, so the retraction belongs here too. The chat-lane and n=31 agentic results above are
unaffected, because they predate the opencode backend entirely and ran through `pi`.

## Typed lane: Omarchy's own skills, on the bench written for them

In all ten counted series of the typed lane, the seven skills that Omarchy 4.6 installs raised
the machine checks passed on `omarchy-agentic-stock-skills`, the bench whose twelve tasks those
skills cover. No difference on the two control benches reached p < 0.05, and in most series they
sat at or near their ceiling. Five of the ten series reach p < 0.05 on the stock-skills bench in a
paired test, and most cells are one repeat, so the page claims the direction and not the size. These runs test Omarchy's skills and say nothing about this repository's `omarchy`
skill.

**What a typed case is.** The runner opens pi, the agent harness, in a terminal on a test VM's
desktop, types the prompt as keystrokes, waits for the turn to end and then grades the machine
with each task's checks. Every case runs twice, back to back on the same VM. The `none` arm runs
pi with `--no-skills` and an empty mount over Omarchy's skill directory, so the agent can neither
load nor read the skills. The `stock` arm leaves pi's own skill discovery on, so the agent sees
the seven skills the installed Omarchy release ships. A run is one model, served by llama.cpp on
an RTX 3090, with a 900 second limit per case.

**The rounds.** Each round is its own series, and no figure pools across rounds.

| round | dates | repeats | models, by VM | Omarchy and pi | runs counted |
| --- | --- | ---: | --- | --- | --- |
| 1 | 2026-12-03/04 | 1 | qwen3-coder 30B on test4, Qwen3.8 27B on test3, Inkling UD-Q4_K_XL on test1, Inkling IQ3_S on test2 | `4.6.0rc3-1`, pi 1.7.0 | 136 to 138, 141, 143, 145, 146, 148 to 154, 156 to 162, 164 to 170 |
| 2 | 2026-12-04 | 1 | Inkling IQ3_S on test3, Qwen4 35B A3B on test4 | `4.6.0rc3-1`, pi 1.7.0 | 174 to 180, 182 to 188 |
| 3 | 2026-12-04/05 | 3 | Inkling IQ3_S on test3, Qwen4 35B A3B on test4 | `4.6.0rc3-1`, pi 1.7.0 | 190 to 192, 195 to 198, 200 to 202, 205 to 208 |
| 4 | 2026-12-06 | 1 | Inkling IQ3_S on test3, Qwen4 35B A3B on test4, generating at the same time | `4.6.0-1`, pi 1.8.0 | 212 to 214, 216 to 219 |

| label on this page | recorded as |
| --- | --- |
| qwen3-coder 30B | `qwen3-coder-30b-56k-llamacpp@pi` |
| Qwen3.8 27B | `qwen3.8-27b-q4kxl-96k@pi` |
| Inkling UD-Q4_K_XL | `inkling-2-mini-q4kxl-96k-low@pi` |
| Inkling IQ3_S | `inkling-2-mini-iq3s-131k-low@pi` |
| Qwen4 35B A3B | `qwen4-35b-a3b-iq4xs-131k-low@pi` |

Each round counts one finished run per model and bench, for seven benches: four Omarchy benches,
the stock-skills bench and the two general-Linux controls. Where a round runs a bench a second
time, the journal says which run counts. Round 4 is not yet in the journal and was counted by the
operator on 2026-12-06. What keeps the series apart:

- **Round 1 against the rest.** In round 1 test1 and test2 ran on the workstation and test3 and
  test4 on two Ryzen 7 2700 hosts, so its timings do not compare across models. Inkling
  IQ3_S moved from test2 to test3 after round 1, so its round 1 timings do not compare with its
  later ones either.
- **Round 4 against rounds 2 and 3.** The VMs moved to the `4.6.0-1` release and pi 1.8.0.
  Inkling IQ3_S was served from a rented RTX 3090 in the cloud on the same llama.cpp build with
  the same flags, and Qwen4 from the local card. For the first time both models generated at
  once, each case starting together on both VMs. Runs 212 and 213 used an earlier version of that
  simultaneous start with looser timing, which does not affect grades. Round 4 timings do not
  compare with rounds 2 and 3.
- **Runs 57 to 122 are not drawn.** They used other layouts, models served by Ollama, the
  `4.6.0rc2` images and, before run 114, a no-skills arm that could still read the stock skills
  from disk. Runs 119 to 122 were a three repeat round on two benches before the stall and loop
  rules existed, with each model on two VMs. The journal's entry of 2026-12-02 has those figures.
- **Left out of the counted rounds:** runs 193, 203 and 215 finished but each lost one case to a
  setup error in the restore step (`rm: cannot remove '.local/state/omarchy'`), so the bench was
  run again as runs 195, 205 and 216. Runs 134 and 139 were stopped. Canary runs are not exported.

<!-- figure: results-typed-stock-skills -->

**The statistic is `lift_test.py`'s paired line.** For a run whose arms are `none` and `stock`
the tool pairs each `stock` case with the `none` case of the same model, task and repeat, scores
each case as checks passed over checks graded, and tests the mean difference with a sign-flip
test. The site build imports the tool and calls those functions, so the page and the commands
above print the same means and p values. With one repeat a series has twelve pairs on the
stock-skills bench, three on `linux-agentic-triage` and two on `linux-agentic-deep-triage`, and
many pairs are tied at zero. That is why a gain of twenty points can still miss p < 0.05, and why
a control with two or three pairs cannot reach it at all.

<!-- figure: results-typed-lift -->

The controls are near their ceiling in most series, and a bench at its ceiling cannot show a gain
in either direction. With two or three pairs per control bench in a one repeat round, they can
show neither that the stock skills lifted general-Linux work nor that the skills cost nothing
there. Round 3, with six and nine pairs, is the only round where a control could have reached
p < 0.05, and neither did.

<!-- figure: results-typed-tasks -->

<!-- figure: results-typed-cost -->

A case that the runner ended still counts, because the grade is what the model left on the
machine. Qwen3.8 27B ran into the time limit and qwen3-coder 30B into the stall and loop rules
more than the other models, which lowers their scores in both arms. The table holds every
statistic the export records for these cases, per model, round and arm.

<!-- figure: results-typed-stats -->

**What the typed lane does not claim.**

- **Nothing about this repository's skill.** The `stock` arm loads the skills Omarchy installs.
  No typed run in these rounds used `skill:omarchy`, so the chat-lane and agentic results above
  stand as they were.
- **No size of effect.** Rounds 1, 2 and 4 are one repeat per cell. Round 3 has three, and its
  repeats share their tasks, so the test treats as independent what is not, and its p values
  are too small by an amount nobody measured.
- **No ranking of models.** Each round is a different series, the rounds are not pooled, and
  timings compare only between the models of one round.
- **No cost of the skills in time or tokens.** The medians move in both directions between the
  arms from one series to the next, and cases the runner cut short shorten both.

## Which models can be measured at all

Separate from whether a skill helps: **only 4 of 14 local models can drive an agent loop**,
and the ones that fail do so for reasons no skill addresses, emitting tool calls as prose or
pseudo-XML. See [MODELS.md](MODELS.md) for the ladder and
[ZEN.md](ZEN.md) for the cloud terrain.

That distinction is the reason this bench exists. A model that cannot act and a model that
finds the task trivial produce different scores, but a model out of VRAM, one that times out,
and one that cannot emit a tool call all produce the **same** score: the untouched floor.

## What is not claimed

- **Nothing about the corpus skill.** Every number above measures the *upstream* Omarchy
  skill. The corpus-backed skill this repository exists to build has not been written.
- **Nothing about real users.** These are seeded VMs and graded assertions, not people.
- **Nothing durable about specific models.** Providers retire and replace them; the runs are
  dated and the ids are recorded so a figure can be attributed rather than assumed current.
