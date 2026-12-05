# Does the skill help? What was actually measured

Every number here comes from [results/](results/), which is tracked, so each one can be
recomputed from a clean clone with no database and no container. `lift_test.py` reads
that export whenever the database is absent, and `--export` forces it:

```sh
python3 skillbench/tools/lift_test.py 28 31 --export     # the agentic null
python3 skillbench/tools/lift_test.py 34 --export        # a chat-lane result, split by task group
```

**182 runs, 5,252 cases, 21,521 graded assertions** as of 2026-12-05.

The findings on this page rest on runs 1 to 46. The export also holds the runs numbered 47 to 208, which
are mostly the typed lane: a real harness on a test VM with the prompt typed in as keystrokes. Those
runs are one repeat per cell up to run 188 and three from run 190, are a separate series from the
runs below, and support no claim on this page yet. They include runs that were stopped or lost, which stay in the export on purpose.

<!-- figure: results-totals -->

## The short answer

The Omarchy skill produces a large, replicated, Omarchy-specific improvement when a model is
**asked what to do**, and no improvement at all when an agent is **left to do it**. Those are
two different questions and the bench keeps them apart on purpose.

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
