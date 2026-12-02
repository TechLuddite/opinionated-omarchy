# OpenCode Zen: what the API actually does

**Measured 2026-09-04** against `https://opencode.ai/zen/v1` with one account key. The
local-model sibling to this file is [MODELS.md](MODELS.md), and it exists for the same
reason: establish the terrain *before* designing runs, because a model that cannot be
reached and a model that fails the task look identical in a score column.

Re-check any of this with:

```sh
python3 skillbench/tools/probe_zen.py snapshot -o /tmp/zen-a.json
python3 skillbench/tools/probe_zen.py diff /tmp/zen-a.json /tmp/zen-b.json
```

## The shape of it

`POST /zen/v1/chat/completions` and `GET /zen/v1/models`, OpenAI-compatible, with
`Authorization: Bearer <key>`. **The account key reaches the raw API**, so the bench can
drive it directly rather than through the opencode CLI. What that traffic bills against was
the open question at signup, and the answer, settled further down, is the pay-as-you-go
balance rather than the Go subscription.

```
listed 66 | probed 59 | reachable 18 | HTTP 500 on 38
```

<!-- figure: zen-reachability -->

## Reachable, and the ladders they form

| family | rungs |
| --- | --- |
| GLM | `glm-5` → `glm-5.1` → `glm-5.2` |
| MiniMax | `minimax-m2.5` → `m2.7` → `m3` |
| Kimi | `kimi-k2.5` → `k2.6` (listed, returns 401 `Model is disabled`) → `k3` |
| Qwen | `qwen3.5-plus` → `qwen3.6-plus` |
| DeepSeek | `deepseek-v4-flash` → `v4-pro` |
| free | `ling-3.0-flash-fin-free`, `nemotron-3-ultra-free`, `nemotron-3.5-lightning-free`, `laguna-s-2.1-free`, `big-pickle`, `mimo-v2.5-free` |

Five within-family ladders under one key. The table names 19 models and 18 are reachable,
because `kimi-k2.6` is the disabled one. That is the instrument the open question needs,
which is not "does the skill help" but **over what capability band does it help**: the
local work established that nothing helps a model which cannot emit a tool call, and run
28 established that nothing helps a model already capable enough to finish the task.

## Six things that will corrupt a run if you do not know them

<!-- figure: zen-request-path -->

### 1. Half the reachable models return no `content` at all

Twelve of the eighteen returned `null` or empty `content` on a short prompt, with the
answer in **`message.reasoning`** instead. `app/runner.py` used to read `content` alone, so
those cases recorded as "said nothing" with status `ok` and graded as a zero.

`_answer_of` now falls back to `reasoning` and records **`case_result.output_source`** as
`content`, `reasoning` or `empty`. The source is recorded rather than hidden, because
grading a reasoning trace is not the same as grading an answer: a trace may consider and
reject the trap before settling on the right command, so a `regex_forbidden` check can fire
on a model that got it right. Anything comparing the two has to be able to see which is
which.

### 2. `options{}` was never applied, on either server

Generation parameters used to be sent in an Ollama-native `options` object. The
OpenAI-compatible `/v1` endpoint ignores it. Measured both ways with
`options.num_predict = 8`:

| server | completion tokens returned |
| --- | ---: |
| Ollama `/v1` | 80 |
| Zen `/v1` | 172 |

<!-- figure: zen-options-ignored -->

So **no chat-lane run has ever applied the temperature its spec asked for**, including the
+29.3 pt baseline; every one used the server default. Both arms of a paired run were
equally affected, so past comparisons stand on their own terms, but a run made after this
fix is not comparable to one made before it.

### 3. `max_tokens` is honoured inconsistently, and a small cap is worse than no cap

`ling` stopped at exactly the 24 requested. `big-pickle` returned 257 against a request for
8. Treat the cap as advisory.

More importantly, the reasoning models above spend their budget *before* producing any
content. At `max_tokens: 8` only 6 of 59 models produced text. Re-probing the 12
silent ones at 512 turned 9 of them into real answers, while `kimi-k2.5` and `k2.6` still
returned empty after burning all 531 tokens on reasoning and `mimo-v2.5-free` errored.

A truncated answer is the worst outcome available at any price. Input is billed whether or
not the model reaches a conclusion, so a `skill:omarchy` case that stops mid-reasoning has
paid for its 3,286 input tokens and returns nothing gradeable. Saving output tokens by
capping low is a false economy when the input dominates and the case has to be re-run.

The runner therefore sends `max_tokens` only when a spec asks for one. The right default is
an open question rather than an oversight.

### 4. An unreachable model returns a bare 500

Not a 402, not a 403. `{"error": "Internal server error"}`, indistinguishable from a real
outage, on 38 of 59 models. `_status_of` classifies a provider 5xx as **`unavailable`**
rather than `error`, so an unconfigured model cannot be read as one that failed the task.
**Filter `unavailable` out before scoring.**

Only one model gave an honest message: `kimi-k2.6` returned 401 `Model is disabled`.

### 5. Model ids carry no tag

`_resolve` appends `:latest` for Ollama. A gateway id is a plain string, and
`glm-5.2:latest` does not exist. The tag is applied only when the chat base *is* the Ollama
base. The agentic lane still resolves against Ollama, because `pi` runs on a VM talking to
the local server.

### 6. The endpoint 403s Python-urllib's default User-Agent

Any named agent is accepted, so identify yourself rather than impersonating a browser.
`httpx`, which the runner uses, sends its own and is unaffected: verified 200 from inside
the container. Same family as the Anubis block on `wiki.archlinux.org` already noted in
[CLAUDE.md](../CLAUDE.md), where the request is fine and the client string is what gets
refused.

## Two providers, and only one of them costs anything

`opencode models` reports **`opencode/` (69 models, pay-as-you-go)** and **`opencode-go/`
(27 models, the subscription)**. They are different providers, and the prefix is the whole
difference. Every model that returns "not supported" over `/zen/v1` (`glm-5.3`,
`glm-5.3-flash`, `qwen3.8-flash`, `qwen3.7-plus`, `longcat-2.0`, `omen-alpha`, `hy3`,
`hy4-preview`, `mimo-v2.5-pro`, `kimi-k2.6`, `minimax-m2.7`, `muse-spark`) is a Go model,
reachable only under `opencode-go/` and only through the CLI.

**Go usage is free at the margin.** Measured against the account balance: `opencode/` moved
it by exactly what `opencode stats` reported, and five `opencode-go/` sessions moved it not
at all while `stats` still claimed about two cents. So **`opencode stats` reports notional
cost and does not distinguish covered from billed.** The TUI's `$0.00` is the honest number.

That makes the agentic lane free to run across all 27 Go models, which is why
`estimate_cost.py` is a chat-lane tool and stops at the `opencode/` roster.

## Tokens are the scarce resource, and a run has a price

**API calls bill the pay-as-you-go balance per token.** Confirmed by watching the balance
move 2 cents across a probe session. The Go plan's request-per-5-hour caps, 110,000 down to
1,350 by model, govern its own routing and **do not cover this endpoint**. An earlier draft
of this file said the opposite; the balance moving is what settled it.

That matters because output is priced three to five times input and the models worth
testing emit long reasoning traces before answering, so a run that looks cheap on input can
be dominated by output.

[tools/estimate_cost.py](tools/estimate_cost.py) prices a run before you launch it. Per-case
token use was measured from the 272 local chat-lane cases banked on 2026-09-04, not assumed,
and those means are pinned in the tool rather than recomputed from the export:

| variant | input | output |
| --- | ---: | ---: |
| `none` | 127 | 654 |
| `skill:omarchy` | 3,286 | 320 |

<!-- figure: zen-case-tokens -->

One 2-task bench at 31 repeats and two variants is 124 cases. With output tripled to allow
for reasoning traces:

| scope | cost |
| --- | ---: |
| six free models | $0.00 |
| `deepseek-v4-flash` | $0.17 |
| eight cheapest paid models | $3.60 |
| all eleven paid models | $9.13 |
| `kimi-k3` alone | $3.35 |

<!-- figure: zen-run-cost -->

So a full ladder on one bench at full statistical power is affordable, and the whole suite
across many models is not: all 12 chat benches at 31 repeats, output tripled the same way,
is $3.16 on the cheapest paid model and $63.69 on `kimi-k3`. **Pick one bench with headroom
and walk the ladder**, rather than running the suite.

Every measured figure above came from a local model, and most local models are not reasoning
models. Treat the 1.0 multiplier as a floor rather than an estimate.

Rate limits still exist and are easy to trip: repeated probing of the free models returned
`429 Rate limit exceeded` within one session.

The **agentic lane remains unpriced**, because the runner invokes `pi` without `--mode json`
and has never recorded turns or tokens per case. That is now a cost prerequisite, not only a
diagnostic one.

## Driving opencode as the agentic agent

`params.agent: "opencode"` switches the agentic lane from `pi` to `opencode run`. Four
things are load-bearing and each one cost a run to find, because all four produce the
**same** symptom: every case scoring the bench's do-nothing floor while the transcript shows
the agent reading exactly the right files.

- **Grant `external_directory` permission, or the agent is refused silently.** opencode
  defaults to `external_directory: {"*": "ask"}`, and `run` is non-interactive, so **"ask"
  means auto-reject** for any tool call outside the working directory. The refusal records
  **no error on the case**: status stays `ok` and the transcript ends at
  `reason: "tool-calls"`, which is exactly what a model choosing to stop looks like. It
  voided runs 43 to 46, hitting 32/40 cases on one task and 20/20 on another, and produced
  two published conclusions that had to be withdrawn. `app/runner.py` writes
  `permission.external_directory: {"*": "allow"}` per case. **The only string that
  distinguishes it is `auto-rejecting`, and it appears in the tmux output rather than the
  JSON event stream.**
- **`--dir "$HOME"` is required.** opencode asks permission for any write outside its
  working directory, and `run` is non-interactive, so the call returns *"The user rejected
  permission to use this specific tool call"* and the agent continues as though it had
  chosen not to act. The bench works in `/tmp/skillbench/<window>` while every task edits
  `~/.config/...`, so without this flag **no case can ever pass**. Omarchy's own launcher
  solves the same problem with `opencode --auto`, which `run` does not accept.
- **Do NOT relocate `HOME` to control skills.** It works, and it also removes the config
  the task operates on, so both arms floor for a reason unrelated to the skill. Rewrite
  `~/.agents/skills` in the real HOME instead, fresh every case.
- **The skill arm must be built, not assumed.** Omarchy symlinks `omarchy` and
  `diagnose-crash` into `~/.agents/skills` on every install, host and VM alike, so a bare
  arm silently carries the skill it is the control for. There is no bare condition on a
  stock Omarchy machine.

The credential is provisioned once by `tools/install-agent-key.sh` and read from the VM's
login shell; the runner handles no token. Note that Omarchy's `.bashrc` returns on line 5
for non-interactive shells, which is why the key goes in `~/.bash_profile`.

`--format json` gives turns, tokens, tool calls and cost per case. The lane had none of
that from run 18 until now: a 16-character median transcript and no token accounting at
all, which is why it could never be priced and why three separate harness bugs looked
exactly like model incapability.

## The account settings do nothing here

Three toggles were flipped on and then off again, with a full snapshot at each step:

| setting | effect on listing | effect on reachability |
| --- | --- | --- |
| allow models that train on request data | none | none |
| allow models hosted in China | none | none |
| use available balance after usage limits | none | none |

Only the **per-model enable toggles** moved anything, and they moved it a long way: 20
models listed became 66. The three above sit under a heading reading "control which
providers are used for **routing**", which is the likely explanation: they govern how the
CLI picks a model when you have not named one, and naming a model explicitly over the API
leaves nothing to route. Unconfirmed.

## Key handling, because the key is all-or-nothing

There is no way to scope a Zen key, so blast radius is managed at our end.

- **The key never leaves the host.** It lives in `skillbench/secrets/zen.env`, mode 600,
  in a directory gitignored since before it existed.
- **Environment only**, via `SB_CHAT_API_KEY`. Never a spec field, never a command-line
  argument, so it cannot reach a bench file, the results database or the process table.
- **Never onto a test VM.** The agentic lane runs `pi` *on* a disposable machine with
  NOPASSWD sudo, under the control of the agent being measured. When that lane goes cloud,
  put a header-injecting relay on the host bound to `192.168.122.1` and point the VM at it,
  mirroring how the VMs already reach Ollama. The VM then holds nothing worth stealing.
- The runner records the request **body**, not headers, so the key does not reach
  `case_result.request` or the tracked export.

## Three questions this file left open, and what closed them

1. **Does Go cover API calls, or do they draw on pay-as-you-go balance?** Closed on
   2026-09-04 by reading the balance before and after a measured batch: an API key means
   pay-as-you-go, on `/zen/v1` and on `opencode run` alike. Go is reachable only through the
   CLI under the `opencode-go/` provider prefix, where it is free at the margin, as the
   section on the two providers above records.
2. **Why does every Western-lab model return 500?** Closed on 2026-09-04: `grok-4.6`,
   `gpt-5-nano`, `claude-haiku-4-5` and `gemini-3.5-flash-lite` all work through
   `opencode run` on the same key. The API endpoint serves a subset of the account's models,
   and the BYOK hypothesis an earlier draft of this file offered was wrong.
3. **Which ids do the Go page's models use?** Closed on 2026-09-05: `opencode-go/<id>`,
   through the CLI only. `glm-5.3`, `glm-5.3-flash`, `qwen3.8-flash`, `qwen3.7-plus`,
   `longcat-2.0` and `omen-alpha` were never wrong ids, they were the wrong provider.
