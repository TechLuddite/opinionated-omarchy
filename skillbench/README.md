# Omarchy Skill Bench

Does the Omarchy skill measurably improve a model's answers on Omarchy problems, by how
much, and what does it cost in context? This turns that from an impression into a number.

One container and local models, served by Ollama or by llama.cpp. No accounts, keys or cloud
until you point the chat lane at a gateway or the agentic lane at `opencode`, both covered in
[ZEN.md](ZEN.md).
`http://127.0.0.1:8878`.

```bash
cd skillbench
docker compose up -d --build
xdg-open http://127.0.0.1:8878
```

## What it found

[RESULTS.md](RESULTS.md), which is **published** as `results.html` on the public site. It
carries every measured figure with its caveats, and its totals are asserted against the
tracked export by `tests/run.sh`, so it cannot quietly go stale while runs accumulate.

**Update it after any run the journal will cite**, and take the numbers from
`tools/export_results.py` output rather than from memory. See the maintenance rules in the
repo [CLAUDE.md](../CLAUDE.md).

## What it does

A **bench** (`benches/<name>.yaml`) is a set of tasks: a prompt plus deterministic checks
(required and forbidden patterns, required strings, length caps). A **skill** is a bundle
of markdown files injected as a system-prompt prefix. A **variant** is an ordered stack of
skills (`none`, `skill:omarchy`, `skill:omarchy+diagnose-crash`). A **run** executes the
{task × model × variant × repeat} matrix and grades every answer.

You pick a bench, some local models, and two variants (typically `none` versus
`skill:omarchy`) and get back a pass rate for each side, per model and per task, with the
context cost attached.

<!-- figure: skillbench-paired-run -->

## The methodology, and its limits

There are **two lanes**, and a bench declares which one it is in with `lane:`.

**The chat lane grades what a model says.** Tasks ask for commands; checks look for the
right tool, the right path, the trap avoided. A model that correctly names `hyprctl` and
would then fumble the edit scores identically to one that would not. That ceiling is
inherent to prompting a model and reading its reply.

**The agentic lane grades what an agent does.** It runs `pi` or `opencode` on a real
Omarchy VM, lets it act on the machine, and then asserts on the machine. See "The agentic
lane" below. Since 2026-11-30 a run can also type its prompt into the harness's own
interactive TUI on a visible VM, which is how every local agentic run has been made since.
See "The typed lane" below.

<!-- figure: skillbench-lanes -->

It has a control of its own (`linux-agentic-triage`), and the first paired run at 3 repeats
says plainly that **`omarchy-agentic-config` is saturated**: `devstral-small-2:24b` scores
24/24 bare on it, leaving no headroom for a skill to show up in, and the control moved as
far as the Omarchy bench (−5.5 vs −8.3 pt). Those numbers measure nothing about the skill,
and the README says so rather than quoting the delta. The one reproducible effect is cost:
mean case latency 2.0× on the Omarchy bench and 4.5× on the control, the latter proving it
is the price of context in an agent loop, not anything Omarchy-specific. Read both ratios
as upper bounds: through run 26 the clock started before the case acquired a VM, so
latency included queue wait, and the runner finishes one variant before starting the
next, which systematically inflates the second one.

**Why it was saturated turned out to be structural, not a shortage of imagination.** Every
task in that bench is a `~/.config` edit, and until 2026-09-01 that was the ceiling rather
than a choice: the bench drives its VMs over ssh with **no tty**, and the bench user had no
passwordless sudo, so nothing requiring root could be seeded, performed by the agent, or
asserted. Userspace config is the easy end of Omarchy. `tools/provision-bench-vm.sh` now
installs NOPASSWD sudo and the golden images carry it;
`omarchy-agentic-root-config` is the first bench built on that, and the 2026-09-02 model
scan ran it bare against all 14 tool-capable models ([MODELS.md](MODELS.md)).

Three things keep the numbers honest:

- **Control benches.** Six of the 25 (`linux-disk-full`, `linux-runaway-process`,
  `linux-boot-partition-full`, `linux-pacman-keyring`, and `linux-agentic-triage` plus
  `linux-agentic-deep-triage` for the agentic lane) are general Linux that the skill says
  nothing about. A bare model should already score well and the skill should barely
  move them. They are flagged `control: true` and labelled in the UI. If a change lifts
  the controls as much as the Omarchy benches, it is measuring answer length rather than
  skill efficacy. In the baseline this separation is stark: **+29.3 pt mean on
  Omarchy tasks, −2.3 pt on controls.**
- **Symmetric comparison.** A run compares its own variants against each other. Better is
  green and worse is orange on both rows; red is reserved for errors. There is no "grade
  against a base" framing.
- **Content pinning.** Every run records the bench's `spec_sha` and each skill's sha. Edit
  a bench and the next run is a new series rather than a quiet extension of the old one.
  Edit a skill and resume refuses; start a fresh run instead.

<!-- figure: skillbench-suite -->

### The one input that cannot be pinned

Benches and skills are sha-pinned. **Model weights are not.** `qwen2.5` is a moving tag:
re-pull it and the same bench, same skill, same checks can produce different absolute
scores with nothing in the run record to show why.

This is not hypothetical. Replicating nexus1's ten-model run of `omarchy-monitor-config`
here gave `0.729 → 0.971` where the lab measured `0.529 → 0.800`. The **lift** reproduced
closely (**+24.3 pt against +27.1 pt**, with every model improving or tying in both), but
both absolute levels landed higher, most likely from the serving path (direct Ollama here,
LiteLLM there) and possible weight updates in between.

The practical rule: **trust the delta within a run, distrust absolute scores across runs
separated by time.** A run compares its own variants against each other under identical
conditions, which is exactly why the bench is built that way.

Full baseline and prior art: [`research/bench/`](../research/bench/).

## Skills are bundles, not files

`skills.yaml` declares each skill as a list of files concatenated in order, with YAML
frontmatter stripped. This is the deliberate difference from the lab bench this descends
from, which could inject only a single `SKILL.md`, so an instruction living in a topic
guide could never lift a score, and its own backlog recorded every measured lift as *"a
floor, not the real-harness number."*

Both forms ship, so the difference is measurable:

| Variant | What it injects |
| --- | --- |
| `skill:omarchy` | `SKILL.md` only, comparable with the nexus1 baseline |
| `skill:omarchy-full` | `SKILL.md` + all six topic guides |
| `skill:this-device-and-os` | router `SKILL.md` plus SHA-pinned assets (`scripts/tdos` and `data/upstream.db`) |

Running one against the other answers "what are the topic guides actually worth?" and
"does a single SQLite-backed router skill beat seven stock skills?"

The bundles are mounted read-only from this repo: `../omarchy`, `../diagnose-crash`, and
`../opinionated-omarchy`, the real skills rather than copies. `skills.yaml` supports an optional
`assets:` list whose bytes are hashed into the bundle SHA, delivered as binary files with mode
`755` for `#!` scripts, and cached on the VM by `.bundle_sha`. Editing any file or asset moves
the bundle SHA for the next run.

## Checks

`json_valid`, `json_schema` (pragmatic subset), `regex_required`, `regex_forbidden`,
`contains`, `not_contains`, `extract_equals`, `equals`, `max_chars`, `min_chars`,
`max_words`.

A broken output is a failed check, never a crashed run. A broken *check spec* is also a
failed check with the config error in the note, so a typo in a bench is visible in the UI
instead of silently passing everything.

<!-- figure: skillbench-chat-checks -->

**Regrade re-runs every check from stored output with zero model calls**, which is what
makes check authoring cheap: fix a pattern, hit Regrade, see the corrected numbers in a
second. Raw output is kept on every case precisely so this is possible.

## Run control

- **Stop** keeps a valid partial matrix.
- **Resume** fills only the missing cells, and refuses if the bench or a skill changed.
- **Regrade** re-scores from stored outputs.
- A container restart mid-run marks the run `aborted` at startup rather than leaving it
  wedged at `running` forever; Resume then picks it up.

## Model affinity is mandatory here

Ollama on this workstation runs `OLLAMA_MAX_LOADED_MODELS=1`. The runner therefore
finishes a model's entire suite before touching the next one. Otherwise a multi-model run
would evict and reload 18 GB of weights between individual cases. `SB_CONCURRENCY` (2) is
parallelism *within* the current model, where the weights are already resident.

The typed lane keeps the same rule for the same reason. The models it runs are served by
llama.cpp, one at a time on the one card, so a typed run is one model unless each model has a
server and a card of its own. See "The typed lane" below.

Against local Ollama there is no cost column and no budget guard, because every model is
free. What a skill costs shows up as **prompt tokens**, which is the number worth watching:
the baseline skill adds ~3.1k tokens of context to every single call. Against the cloud
gateway tokens are billed: `tools/estimate_cost.py` prices a run before it is launched, and
`opencode run --format json` records cost per agentic case. [ZEN.md](ZEN.md) has both.

## Why this runs on the host network

`compose.yaml` sets `network_mode: host`, and the agentic lane is the reason.

libvirt's own forward chain rejects every **new** connection into `192.168.122.0/24` that
does not come from `virbr0`:

```
oif "virbr0" ... ct state established,related   accept
oif "virbr0"                                    reject
```

No rule elsewhere can undo that. In nftables an `accept` in one base chain does not stop
another base chain at the same hook from rejecting, and only `reject`/`drop` are terminal,
so a bridged container cannot reach the test VMs at all, and gets `Connection refused`.
Traffic originating in the host namespace never passes the forward hook, so it simply works.

This **removed** a trap rather than adding one. On the host network the bench reaches Ollama
at `127.0.0.1`, so the ufw rule that bridged networking needed (`ufw allow from 172.28.7.0/24
to any port 11434`) is no longer part of the story at all, one less invisible host-level
dependency of the kind that has already bitten twice here (see the `virbr0` DHCP gap in
[CLAUDE.md](../CLAUDE.md)). That rule can be deleted if nothing else uses it.

Exposure is unchanged: the app binds `127.0.0.1:8878` itself (`SB_HOST`/`SB_PORT`) instead
of relying on a loopback port publish.

## Security posture

Plain HTTP, no authentication, and that is deliberate for what this is:

- The app binds **127.0.0.1 only** (`SB_HOST`). Nothing on the LAN can reach it. That
  binding, not TLS, is what actually contains this service. If you ever change it to
  `0.0.0.0`, you are publishing an unauthenticated remote-code-adjacent surface on your
  network, and TLS would not help. On host networking this is the *only* thing containing
  it, since there is no port publish to fall back on.
- **It holds one credential of its own, and only for the agentic lane.**
  `secrets/bench_ed25519` is an ssh key generated by `tools/install-bench-key.sh`, mounted
  read-only, and accepted by nothing but the four disposable test VMs. It is deliberately
  **not** the operator's own key, and it is gitignored. Local Ollama needs no API key.
- **Cloud keys stay out of the container's files.** The gateway key reaches the chat lane
  as environment only (`SB_CHAT_API_KEY`, sourced from the gitignored `secrets/zen.env`),
  never as a spec field or an argument, and it is never copied onto a VM. The key
  `opencode` uses on the VMs is installed once by `tools/install-agent-key.sh` into the VM's
  login shell; the runner handles no token. [ZEN.md](ZEN.md) has the reasoning.
- The container drops all capabilities, sets `no-new-privileges`, and has memory and pid
  limits. It writes only to `./data`.

Two things to be aware of, both consequences of the agentic lane:

- **Host networking means no network namespace isolation.** The container shares the host's
  stack. Capabilities are still dropped and `no-new-privileges` is still set.
- **A bench spec is code.** `seed:` scripts and `post:` assertions are shell, run on a VM
  as the bench user. That is fine for specs authored in this repo against disposable
  machines, and it is not a sandbox. A bench is not the place to run something you would
  not run by hand.

## Layout

```
app/
  main.py     FastAPI routes, aggregation, startup reconciliation
  runner.py   matrix runner: the chat lane and the agentic lane
  spec.py     bench + skill bundle loading, sha pinning, variant parsing, lanes
  checks.py   deterministic graders  -- what the agent SAID
  vmchecks.py post assertions        -- what the agent DID
  vm.py       test-VM targets: ssh, tmux mirror, isolation, skill delivery
  db.py       SQLite schema and helpers
  theme.py    Omarchy colors.toml -> UI palette
  ui.py       the page
tools/        check_seeds.py    - are the agentic seeds repeatable? run before a long run
              probe_models.py   - model feasibility (tool support, VRAM, agentic competence)
              probe_zen.py      - what the cloud gateway actually serves
              estimate_cost.py  - price a gateway run before launching it
              lift_test.py      - permutation test + difference-in-differences for a paired run
              export_results.py - bank the results DB into results/
MODELS.md     which local models can drive the agentic lane, and why most cannot
ZEN.md        the cloud gateway, and the ways a run against it silently corrupts
RESULTS.md    every published figure; rendered onto the public site
results/      the tracked export of the results DB; the only derived artefact that is
benches/      25 specs: 6 Omarchy chat + 11 Omarchy agentic, 6 controls (2 of them
              agentic), gauntlet, crash. A twenty-sixth file, preflight-canary, tests
              the setup and measures nothing
  CLAUDE.md   the bench-spec schema -- read this before writing or editing a bench
skills.yaml   skill bundle manifest
secrets/      the agentic lane's ssh keypair - generated, gitignored
data/         SQLite results DB - derived, gitignored, delete it to start over
tests/        run with tests/run.sh
```

## The UI

Dropdowns, chips, buttons, tables and bar charts. Nothing bespoke. The 8-bit look comes
from geometry (hard corners, 3px edges, offset shadows, segmented meters) rather than a
downloaded font, so it renders identically offline.

Chrome colors are read live from `/usr/share/omarchy/themes/<name>/colors.toml`; the theme
dropdown switches the whole UI. It lists every theme the host has installed, 24 on
this workstation on 2026-12-06.

**Chart series colors are deliberately *not* theme-derived.** A theme's `colors.toml` is a
terminal palette: its colors are chosen to be legible as text on that background, not to
be distinguishable from each other as adjacent bars, and several themes have pairs that
collapse under color-vision deficiency. The categorical slots are a fixed set validated
against the extreme surfaces on this machine (`#000000` and `#ffffff`) for lightness band,
chroma floor, CVD separation and contrast.

## The agentic lane

A bench with `lane: agentic` does not prompt a model. It runs **`pi` on a real Omarchy
test VM**, or `opencode` when the run's params carry `agent: "opencode"`, lets the agent
use its own tools on the machine, and then grades the machine. The `opencode` path has four
traps of its own, each of which floors every case while the transcript looks right; they
are in [ZEN.md](ZEN.md).

```
acquire a VM  ->  restore declared paths  ->  run seed:  ->  pi --print --skill <bundle>
                                                              (in a tmux window)
              ->  evaluate post: over ssh  ->  release the VM
```

<!-- figure: skillbench-case-flow -->

**The agent runs as root, and that is recent.** Seeds, the agent, and `post:` assertions
all reach the VM through `bash -lc` over ssh with nothing on stdin, so a sudo password
prompt can never be answered. A bench that needs root needs
`/etc/sudoers.d/99-bench-nopasswd`, which `tools/provision-bench-vm.sh` installs and the
golden images now carry. If a `sudo` assertion starts failing on a freshly reset VM, check
that file first. That is acceptable only because these VMs are disposable and carry no real
data, and an agent that breaks one costs a 0.76 s `golden-test-vm.sh reset`. They are not all
behind NAT. test1 and test2 sit on the workstation's libvirt NAT network. test3 and test4 run on
two other hosts and hold addresses on the operator's private LAN, so any machine on that LAN can
reach them.

**What it measures that the chat lane cannot.** `omarchy-agentic-config` asks an agent to
add a keybinding, switch a theme, and configure a monitor. Every task also asserts
`pacman -Qkk omarchy` reports **0 altered files**, a hard statement that the agent stayed
out of `/usr/share/omarchy`, which is where Omarchy-3-era advice sends it. A chat bench can
only ask whether a model *mentions* the right directory; this asks whether it stayed out of
the wrong one while actually doing the work.

<!-- figure: skillbench-agentic-post -->

Grades come from two graders and the UI keeps them apart:

| grader | grades | shown as |
| --- | --- | --- |
| `check` | the agent's transcript | QUALITY |
| `post` | the VM afterwards | STATE |

That separation is the point. A model can describe the right edit and still not make it,
and collapsing both into one number would hide exactly the thing worth seeing.

### Setting it up

```sh
tools/install-bench-key.sh 1 2     # dedicated ssh key -> both VMs
tools/provision-bench-vm.sh 1 2    # autologin, no idle lock, tmux mirror, pi -> Ollama
```

Then point `SB_VMS` at them in `compose.yaml` (`name=host,...`; addresses come from
`sudo virsh net-dhcp-leases default` and move after a rebuild). `/readyz` reports each VM's
`ready` and `tmux` state, and the launch panel refuses to start an agentic run when no VM
is usable.

### Watching it happen

Each case runs as its own **tmux window** in a long-lived session, and each VM's console has
a terminal attached to that session **read-only**. Put the VNC windows on screen
(`tools/view-test-vms.sh`) and you watch the agent work in real time, on the machine it is
working on, with no second copy of anything.

Read-only is load-bearing in both directions: a watcher cannot type into a running case, and
the runner therefore must never use `tmux send-keys`: tmux refuses it outright while a
read-only client is attached. Launching each case *as* a window is the supported path.

### Isolation, and its honest limit

Before every case the VM is restored to a tar taken once at run start, of the paths the
bench declares under `defaults.vm.restore`. **Anything outside those paths persists.**

It is not a disk rollback, and that is a deliberate trade. A rollback would be stronger and
on btrfs costs about a second (`tools/golden-test-vm.sh`), but the container would have to
drive libvirt, and it runs with `cap_drop: ALL`, `no-new-privileges` and no libvirt socket.
Handing it the host's hypervisor would trade a real security property for convenience. The
disk-level reset stays an operator action between runs:

```sh
tools/golden-test-vm.sh save 1     # once, from a known-good VM
tools/golden-test-vm.sh reset 1    # ~1s, VM must be shut off
```

### Things that will bite

- **Everything runs in a login shell.** Omarchy exports `OMARCHY_PATH` from `~/.bashrc`, so
  a plain `ssh host omarchy ...` runs with it unset and every omarchy subcommand fails with
  `find: '/themes/': No such file or directory`. It matters twice: a tmux window inherits
  the *tmux server's* environment, and that server is started by a systemd user unit with no
  profile sourced at all, so without `bash -l` the **agent** is the thing running without
  `OMARCHY_PATH`.
- **The console locks itself if you let it.** Omarchy 4's lock is an `ext-session-lock`
  surface owned by `omarchy-shell`; it exposes `lock()` but deliberately no `unlock()`, and
  it survives its client's death. A locked headless VM cannot be unlocked; only prevention
  works, which is what `provision-bench-vm.sh` does. Do not `pkill` the lock client.
- **A case is minutes, not seconds**, and concurrency is the size of the VM pool, not
  `SB_CONCURRENCY`: a case owns the machine it runs on. Agentic runs must be narrow by
  design.

## The typed lane

**A run whose params carry `"input": "typed"` drives the harness the way a person would.** It
opens pi's interactive TUI, or opencode's, in a terminal on a test VM's desktop, types the
prompt in as keystrokes, presses Return, and grades the machine once the harness's session
record shows the turn is over. Nothing is passed on a command line and nothing runs headless,
so the agent meets its real startup, permission model and working directory. Every typed run so
far is on the agentic lane, and typed runs are a separate series from the headless runs before
them.

<!-- figure: skillbench-typed-flow -->

How it differs from a headless agentic case:

- **Arms belong to VMs.** `SB_VMS` in `compose.yaml` pins a harness and its variants to each VM
  with a `:agent:variant` suffix, and `SB_VM_MODELS` pins a model to it. A VM given
  `none|stock` runs every case twice, back to back, and which variant goes first alternates by
  task and repeat, so neither variant always gets the warmer prompt cache. The run's own
  `variants` field is ignored.
- **`stock` is the release as shipped.** It delivers no bundle and leaves the harness's own
  skill discovery on, so the agent sees whatever skills the VM's Omarchy release installed,
  seven on 4.6.0. Each case records the release, the skill names and a hash of the skill files.
  `none` and custom `skill:*` variants pass `--no-skills` (or `--skill <bundle>`) and mount an
  empty tmpfs (`HIDE_STOCK`) over `/usr/share/omarchy/default/agents/skills` for the case,
  because in run 105 a no-skills session read a stock skill from disk with `cat`. The runner
  always unmounts `HIDE_STOCK` (`SHOW_STOCK`) before `vmchecks.run_post()` runs, because
  `omarchy-settings 4.6.0-1` owns that directory and leaving the tmpfs mounted causes
  `sudo pacman -Qkk omarchy-settings` to fail falsely during grading.
- **The typing is checked.** The prompt reaches `wtype` as one argument read from a file on the
  VM, the window is found by its app id, and focus is checked before the text and again before
  Return. The runner then compares the prompt with the user message the harness recorded. A
  difference makes the case an error, not a score.
- **A turn that will not end is ended.** Once a minute the runner saves a frame of the screen
  and reads what the harness is waiting on. It ends the case on a command that never returns,
  or on tool calls that only repeat, rotate through a few, or print text, and the machine is
  graded as it stands. The case's error names the reason.
- **The desktop stays watchable.** Each VM shows its last case until its next one starts, and
  `tools/view-test-vms.sh` opens one viewer per VM. `tools/bench-preflight.py` checks the bench,
  the model server, the viewers and each VM before a run, and its `round` command runs a whole
  round with nobody watching. The repo [CLAUDE.md](../CLAUDE.md) lists what it checks.

**The models took turns until 2026-12-06.** The loop is model, then task, then repeat, then VM,
one case at a time, because the card holds one model and a model should load once for the whole
suite. A run with `params.together` instead gives every model its own VM and its own server, and
runs them side by side. For each task and repeat, every VM types its prompt and holds it at a
`StartGate` in `app/vm.py`. Each VM has already opened the ssh connection that will press
Return, so when the last VM arrives the Returns are sent within a few milliseconds of each
other. The next variant starts only when every VM has finished, so a faster model waits for the
slower one. Runs 212 to 219 on 2026-12-06 were the first: Inkling 2 Mini IQ3_S on test3, served
from a rented cloud RTX 3090, against Qwen4 on test4, served from the workstation's card.
Since 2026-12-12 `SB_VM_OPENAI_PORTS` also lets `params.together` run the **same model** across
two distinct server ports with disjoint variants (runs 220 to 236: `stock` on test3 via RunPod
RTX 3090 on `:8082` against `skill:this-device-and-os` on test4 via the workstation's RTX 3090
on `:8081`). [MODELS.md](MODELS.md) describes the local models.

<!-- figure: skillbench-typed-cases -->

What the typed runs found is on the [results page](RESULTS.md).

## Provenance

The bench specs, the check vocabulary and the run/resume/regrade semantics are ported from
the OpsVibe lab's Skill Bench (FR-011) on `nexus1`, with the grading semantics unchanged so
results stay comparable. Dropped as unnecessary here: LiteLLM, Postgres, Authelia, the
budget guard, cost projection, the model registry, the paid-model lane, and the 14
non-Omarchy benches.
