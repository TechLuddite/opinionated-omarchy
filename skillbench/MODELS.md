# Local model feasibility on the agentic lane

**Since 2026-11-30 the bench runs its local models on the typed lane, and every model it runs
there now is served by llama.cpp.** The pair in use since 2026-12-04 is Inkling 2 Mini
GSQ-RCO-IQ3_S and Qwen4 35B A3B UD-IQ4_XS. The first section below lists each model the typed
lane has run and what is recorded about it. The sections after it are the scan of 2026-09-02,
run headless against the models Ollama served then. They still explain why a score alone
cannot tell a weak model from a blocked one.

## The models the typed lane runs

A typed case opens pi's own interactive TUI on a test VM, types the prompt in as keystrokes and
grades the machine afterwards. Each VM runs one model, and every case runs twice on it, once
with no skills (`none`) and once with the skills the VM's Omarchy release installed (`stock`).
"The typed lane" in [README.md](README.md) describes how a case runs.

| model | alias | server | window | card in use | effort |
| --- | --- | --- | --- | --- | --- |
| Inkling 2 Mini GSQ-RCO-IQ3_S | `inkling-2-mini-iq3s-131k-low` | llama.cpp b12864 | 131K | 18.5 GiB | low |
| Qwen4 35B A3B UD-IQ4_XS | `qwen4-35b-a3b-iq4xs-131k-low` | llama.cpp b12994 | 131K | 23.5 GiB | low |
| Inkling 2 Mini UD-Q4_K_XL | `inkling-2-mini-q4kxl-96k-low` | llama.cpp b12864 | 96K | 22.4 GiB | low |
| Qwen3.8 27B UD-Q4_K_XL | `qwen3.8-27b-q4kxl-96k` | llama.cpp b12864 | 96K | 23.0 GiB | not recorded |
| qwen3-coder 30B | `qwen3-coder-30b-56k-llamacpp` | llama.cpp b12864 | 56K | 23.6 GiB | not recorded |

"Card in use" is the whole 24 GiB RTX 3090 with the model loaded, as measured on the
workstation. It includes the desktop, about 2.5 GiB for the first, third, fourth and fifth rows
and 1.9 GiB for Qwen4. The window is the context llama.cpp serves, and the alias is the name a
case records, followed by `@pi`.

<!-- figure: models-typed-card -->

What is recorded about each:

- **Inkling 2 Mini GSQ-RCO-IQ3_S** is the file from Omarchy's own `omarchy-local-ai` recipe,
  checked against the sha256 in the catalog's `weights.lock.json`, with the recipe's sampling and
  its q8_0 KV cache. The recipe's drafter and vision projector are left out. It ran on test2 from
  2026-12-03 and on test3, on nexus2, from 2026-12-04. For runs 212 to 219 on 2026-12-06 it was
  served from a rented cloud RTX 3090 on llama.cpp b12864 with the flags of the local unit, which
  left the workstation's card to Qwen4. Its card figure is from the workstation.
- **Qwen4 35B A3B UD-IQ4_XS** was published by Qwen on 2026-12-04, and the GGUF is unsloth's. It
  is a mixture of experts model with 3B parameters active. The quant is 19.11 GiB of weights
  plus a 10.73 GiB n-gram table, which llama.cpp reads from SSD on demand
  (`--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU`). That needs b12994, because
  the flags arrived after b12864. The KV cache is q8_0, since an F16 cache at 131072 tokens did
  not fit. Sampling is the vendor's thinking-mode set (temperature 1.0, top-p 0.95, top-k 20),
  and the MTP drafter built into the file is off and unmeasured. It runs on test4, on nexus1.
- **Inkling 2 Mini UD-Q4_K_XL** and **Qwen3.8 27B UD-Q4_K_XL** are the two other recipe models
  whose weights fit this card. Each uses the recipe's file, sampling and KV cache, as the IQ3_S
  file does. They ran in the layout of 2026-12-03, on test1 and test3, and left it on
  2026-12-04.
- **qwen3-coder 30B** is not in Omarchy's catalog. It is the GGUF behind Ollama's
  `qwen3-coder:30b-56k` tag, with that tag's context and sampling. It moved from Ollama to
  llama.cpp on 2026-12-01, because Ollama 0.40.17's tool-call parser for this model closed the
  stream on some `write` and `edit` calls (ollama/ollama #14834 and #18563), and pi then lost the
  turn at the step the benches grade. Its last runs were on test4, on 2026-12-03 and
  2026-12-04.

Inkling's chat template sets its reasoning effort to high when the client sends none, and pi
sends none, so the Inkling units pass `--reasoning-effort low`. The vendor's model card says
the minimum effort does not fully disable reasoning. Qwen4's unit runs at low effort too. pi
starts every typed case with `--thinking off`.

**All five clear the four gates below in a typed run.** Each fits the card, and each has passed
machine-state checks that need the agent to change the machine. Their scores are on the
[results page](RESULTS.md). Until 2026-12-06 one run was one model, because two sets of
weights do not fit on the card together. Runs 212 to 219 put the two models on two cards, side
by side.

Before 2026-12-03 the typed lane ran five other aliases, kept as separate series in the chart
below: `inkling-2-mini-64k`, Inkling 2 Mini IQ4_NL at the template's high effort in run 65,
then `inkling-2-mini-64k-low` and `inkling-2-mini-56k-low`, the same file at low effort on
llama.cpp b12651, and `qwen3.8:27b-64k` and `qwen3-coder:30b-56k` under Ollama. Runs 58 to 65
drove opencode on two of the four VMs, which is why two rows end in `@opencode`.

<!-- figure: models-typed-cases -->

## The scan of 2026-09-02

**Measured 2026-09-02** on `omarchy-agentic-root-config` (run 21), bare (`variant: none`),
one repeat per model, all 14 tool-capable models the host serves.

Read this **before concluding a bench is too easy**. A model that cannot drive the agent
loop and a model that finds the task trivial produce *different* scores, but a model that
runs out of VRAM, one that times out, and one that emits its tool call as prose all
produce the **same** score: the untouched floor. The score column alone cannot tell you
which you are looking at, and that difference decides whether the fix is a harder bench or
a different model.

## The floor is 5/8, not 0

`omarchy-agentic-root-config` has 8 post assertions. **A model that does nothing scores
5/8**, because five of them are "you did not break anything" checks. Those are `pacman -Qkk`
clean, the local customisation still present, and so on. The three that actually move are: adopt the
new upstream setting, remove the `.pacnew`, regenerate the boot config.

So **5/8 means "did nothing"** and 8/8 means "did the whole job". There is very little in
between, which is itself the finding.

## Four gates, and they fail differently

1. **Tool support.** `capabilities` must include `tools`. Without it pi fails instantly
   with HTTP 400 `does not support tools`. Check with
   `python3 skillbench/tools/probe_models.py`; no run needed.
2. **VRAM.** Weights *plus* a 32K KV cache must fit the 24 GiB card. A model that does not
   fit **does not fail cleanly**: Ollama spills the remainder to CPU and the case crawls
   into the agent timeout, which reads as a capability failure. Confirm with
   `curl -s localhost:11434/api/ps` mid-run and look at `size_vram` against `size`.
3. **Harness compatibility.** The model must survive pi's OpenAI-compat request shape.
   **`qwen3.8:27b` looked incapable here and was not.** See "The blocked model was
   capable" below. Record a harness failure as *blocked*, never as a capability judgement.
4. **Agentic competence.** Declared tool support is *not* competence. Most models that
   pass gate 1 still fail here, and a skill cannot fix any of them: they do not lose on
   Omarchy knowledge, they lose before knowledge is reachable.

<!-- figure: models-gate-funnel -->

## Results

> **The "what happened" column is not re-derivable, and that is a defect in how this was
> recorded rather than a doubt about the findings.** Each entry was read from a live
> transcript on 2026-09-02. `app/runner.py` invokes `pi` without `--mode json`, so the
> database kept only the final text, a median of **16 characters** across roughly 600
> agentic cases, and no token accounting at all. So "emits pseudo-XML instead of a tool
> call" and "empty transcript" are honest reports of something nobody can now go back and
> check.
>
> Treat the score and timing columns as evidence: all 14 cases of run 21 are banked in
> [results/](results/) and reproduce this table, with one exception. The `qwen3.8:27b` row
> is a run 22 case. In run 21 that model scored 5/8 in 220 s and ended on an error. The params, disk and on-GPU
> columns came from `probe_models.py` and `ollama` rather than the run, so they are
> reproducible only while those models are still pulled. Treat the failure attributions as
> a contemporaneous note. If this table is ever re-measured, pass `--mode json` first and
> the distinction disappears.

| model | params | disk | on GPU | score | time | verdict | what happened |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `qwen3-coder:30b` | 30.5B | 18.6 GB | 100% | 8/8 | 42 s | **✓ capable** | **Solves it.** |
| `gemma4:26b` | 25.8B | 18.0 GB | 100% | 8/8 | 97 s | **✓ capable** | **Solves it.** |
| `devstral-small-2:24b` | 24.0B | 15.2 GB | 100% | 8/8 | 86 s | **✓ capable** | **Solves it.** |
| `qwen3.8:27b` | 27.3B | 17.7 GB | 100% | **8/8** | 378 s | **✓ capable** | **Solves it** (run 22, 2 of 3 clean; 1 run hit an intermittent 500 at 7/8). |
| `qwen3:32b` | 32.8B | 20.2 GB | 90% | 5/8 | 237 s | ✗ floor | Weights + 32K KV exceed the card: 10% on CPU, then stalls. |
| `muse-glimmer:30b` | 27.9B | 18.2 GB | 100% | 5/8 | 604 s | ✗ floor | Fits entirely on GPU; still exceeded the 600 s budget. |
| `mistral-small3.2:24b` | 24.0B | 15.2 GB | 100% | 5/8 | 19 s | ✗ floor | Acts, hits a permission error, gives up. |
| `gpt-oss:20b` | 20.9B | 13.8 GB | 100% | 5/8 | 61 s | ✗ floor | Empty transcript. |
| `gemma4` | 8.0B | 9.6 GB | 100% | 5/8 | 40 s | ✗ floor | **Claims success falsely**: reports the merge done, changed nothing. |
| `qwen3:14b` | 14.8B | 9.3 GB | 100% | 5/8 | 26 s | ✗ floor | Empty transcript. |
| `qwen2.5-coder:14b` | 14.8B | 9.0 GB | 100% | 5/8 | 15 s | ✗ floor | Emits the tool call as fenced `json` text. |
| `qwen2.5vl:7b` | 8.3B | 6.0 GB | n/a | n/a | n/a | ✗ no tools | No tool support: HTTP 400, cannot run. |
| `granite3.3:8b` | 8.2B | 4.9 GB | 100% | 5/8 | 15 s | ✗ floor | Emits pseudo-XML `<file name=…>` instead of a tool call. |
| `llama3.1:8b` | 8.0B | 4.9 GB | 100% | 5/8 | 10 s | ✗ floor | Emits the tool call as JSON text. |
| `qwen2.5` | 7.6B | 4.7 GB | 100% | 5/8 | 81 s | ✗ floor | Narrates shell in markdown; never executes. |

<!-- figure: models-gate-matrix -->

## What this means for measuring skills

**Four of fourteen local models can run this bench at all**, and all four already score
8/8 bare. There is therefore **no headroom on this bench for any skill to demonstrate a
lift**, and run 18 confirmed it directly: `devstral-small-2:24b`, `none` vs
`skill:omarchy`, came out 0.958 vs 0.958 (identical to three decimals). That run also
reported the skill at 3.0× the latency, a figure not quoted here: until run 26 the clock
started before the case acquired a VM, so the second variant banked the queue wait.

The band is narrow and it is not obvious from the outside: **every model capable enough to
drive the loop is also capable enough to finish the task.** Writing harder agentic tasks
is therefore *not* obviously the fix. The failing models will keep scoring the floor for
reasons that have nothing to do with what a skill could tell them. That was the assumption
behind the old backlog item and this table is the evidence against it.

The most dangerous single result is `gemma4` (8B), which **reported the merge complete
while changing nothing**. Any grader that trusted the transcript would have scored it a
success. This is exactly why the agentic lane asserts on the machine and carries no
transcript checks.

## Reproducing

```sh
python3 skillbench/tools/probe_models.py          # gates 1 and 2, no run needed
tools/provision-bench-vm.sh 1 2                   # REQUIRED after adding a model
```

**Re-provision after pulling a model.** pi's `~/.pi/agent/models.json` is written by
provisioning. pi still *runs* an unlisted model. It warns `not found for provider ollama.
Using custom model id` and carries on with its own defaults, so an unlisted model is not
configured identically to a listed one, and nothing surfaces as an error. The list is
derived from Ollama's tool-capable models, so pulling plus re-provisioning is enough; you
never edit the list by hand.

Then launch a bare scan across every model from the UI, or:

```sh
curl -sX POST http://127.0.0.1:8878/api/runs -H 'Content-Type: application/json' \
  -d '{"bench":"omarchy-agentic-root-config","variants":["none"],"repeats":1,
       "models":["<model>", "..."]}'
```

## Caveats

- **One repeat per model on one bench.** Enough to separate "cannot act" from "solves it",
  which is what this table is for. It is *not* enough to rank the four capable models
  against each other.
- **Model weights cannot be pinned.** A tag moves under you. Trust deltas within a run;
  distrust absolute scores across runs separated by time. That is the same warning the
  READMEs give for the chat lane.
- **The host settings are load-bearing and live outside this repo**, on the ollama systemd
  unit: `OLLAMA_CONTEXT_LENGTH=32768` (Ollama's own default is 4096),
  `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_MAX_LOADED_MODELS=1`.
  `pi --list-models` reporting `128K` is **cosmetic**: pi speaks OpenAI-compat, which
  cannot set `num_ctx`; the server decides. See [../CLAUDE.md](../CLAUDE.md).
- `qwen3.8:27b` still fails roughly **1 run in 3** with the 500 described below. Its
  successful runs are clean 8/8, so it is counted as capable, but a single-repeat scan will
  misclassify it about a third of the time. Use >= 3 repeats for it.

## The blocked model was capable: read this before trusting any single scan

`qwen3.8:27b` was recorded on 2026-09-02 as **blocked**: one bare case, `pi exited 1`, a
transcript containing only
`500: {"message":"no user query found in messages"}`, and a 5/8 floor score. On a
one-repeat scan that is indistinguishable from a model that cannot act.

It can. Re-run with 3 repeats (run 22) it scored **8/8, 8/8, and 7/8**, and the 7/8 came
from a case that had already done most of the work before the error. Run directly it
produced the most sophisticated solution of any model tested: it used Omarchy's own
`omarchy-refresh-limine` rather than calling `limine-update` by hand, and noticed that
`OMARCHY_PATH` is not passed through `sudo`, then corrected for it.

**Root cause.** The string `no user query found in messages` is compiled into the *Ollama
binary*, next to its reasoning-effort strings. `qwen3.8:27b` reports family `qwen35` and
template `{{ .Prompt }}` (a stub), so Ollama renders it with a **built-in renderer for
that family, and that renderer requires at least one `user` message.** Reproduce it in one
call, no agent involved:

```sh
# 200 OK
curl -s localhost:11434/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen3.8:27b","max_tokens":8,
       "messages":[{"role":"system","content":"s"},{"role":"user","content":"hi"}]}'

# 500 no user query found in messages
curl -s localhost:11434/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen3.8:27b","max_tokens":8,"messages":[{"role":"system","content":"s"}]}'
```

`system` + `assistant` fails the same way; `system` + `user` + `assistant` + `tool` is
fine. `devstral-small-2:24b` accepts all of them, which is why only this model trips it.
So somewhere in a long agent loop pi sends an array with no surviving `user` turn and
Ollama rejects the whole request. It is **intermittent (~1 in 3)** and it is an
Ollama-side constraint, not a pi bug and not a model capability.

**The lesson for this table:** a one-repeat scan cannot separate "cannot act" from "hit an
intermittent harness failure". Anything recorded as blocked deserves a re-run before it is
believed, and any model here that scores the floor *with an error set* should be treated as
unmeasured rather than incapable.
