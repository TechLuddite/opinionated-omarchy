# Opinionated Omarchy

**One thin router skill (`this-device-and-os`), a 790-record audited troubleshooting corpus,
and a real-VM skill benchmark for Omarchy Linux.**

It was vaporware from August through early December. On 2026-12-12 the skill finally shipped
and beat Omarchy 4.6's seven stock skills head to head on the bench. Toilet-training cats
remains unscheduled.

[![The public site](assets/readme/site.png)](https://techluddite.github.io/opinionated-omarchy/)

## Credits

Other people's work is still the best-looking part of this project, so it goes first.

- **[Omarchy Font](https://github.com/markcuda/Omarchy-Font) by [Mark Cuda](https://github.com/markcuda)**,
  MIT. The Omarchy wordmark as a real typeface. It is the first thing on every page of the
  site: the wordmark at the top and every group heading are set in it. Mark built it as a
  fan project, and you can [try it in the browser](https://tinker.markcuda.com/omarchy-font/).
  Omarchy itself is by DHH and 37signals, and the *Delta Corps Priest 1* FIGlet font the
  wordmark grew out of is by CoSMiC cHiLD.
- **[Departure Mono](https://github.com/rektdeckard/departure-mono) by
  [Helena Zhang](https://www.helenazhang.com)**, SIL OFL 1.1. The pixel face behind every
  status chip, section label, tag and footer on the site.
- **[omarchy/](omarchy/) and [diagnose-crash/](diagnose-crash/) by David Heinemeier
  Hansson**, MIT. The upstream Omarchy agent skills, redistributed unmodified from
  [omacom/omarchy](https://github.com/omacom/omarchy). The +29.3 pt chat baseline the bench
  measures against is his skill, byte for byte.

Each licence ships beside the file it covers and CI fails the build if a licence or a
name goes missing from the published site. The full list is [NOTICE](NOTICE).

## What ships today

- **The skill ([opinionated-omarchy/](opinionated-omarchy/README.md)).** `this-device-and-os`
  collapses all seven stock Omarchy 4.6 skills (4,659 B of frontmatter) into one 1,010 B
  router skill backed by `tdos`, a zero-dependency Python 3 dual SQLite FTS5 CLI. It queries
  an immutable `upstream.db` (all 790 corpus records, all 7 stock skills across 117 sections,
  and 3 embedded app/game templates) alongside a persistent `local.db` for per-machine
  overrides, hardware discovery snapshots, and a durable sysadmin logbook.

  ```sh
  cd opinionated-omarchy && python3 build_upstream.py
  ./this-device-and-os/scripts/tdos search "zoom screen share is a black rectangle"
  ```

- **A troubleshooting corpus ([research/](research/README.md)).** 790 real Omarchy and Arch
  desktop problems across 13 categories with verified, copy-pasteable fixes, drawn from 2,443
  sources, searchable by symptom. Every record says how much scrutiny it survived: 169 passed
  an adversarial audit clean and 621 had their fix, cause or danger rewritten by the auditor.
  Browse it at <https://techluddite.github.io/opinionated-omarchy/> or search it from a clone:

  ```sh
  cd research && python3 tools/build_db.py
  python3 tools/ask.py "zoom screen share is a black rectangle"
  ```

- **A skill bench ([skillbench/](skillbench/README.md)).** A container that measures whether
  a skill actually helps a model, with 23 bench specs, 6 of them general-Linux controls, a
  pre-run canary, and two lanes: one grades what a model says, the other drives a real agent
  on an Omarchy VM (including live desktop keystroke typing and dual-GPU simultaneous runs)
  and grades the machine afterwards. Every published figure recomputes from the tracked export
  in [skillbench/results/](skillbench/results/) (206 runs, 5,536 cases, 23,225 graded
  assertions).

- **Measured results, with their caveats attached.**
  - **Head to head, `this-device-and-os` vs Omarchy 4.6's seven `stock` skills (runs 222 to
    236, `inkling-2-mini-iq3s-131k-low@pi`):** across 60 paired Omarchy tasks spanning 13
    counted runs, `this-device-and-os` passed 369/379 checks (97.4%) vs 355/379 (93.7%), a
    mean paired lift of **+4.21 pt** (`p = 0.043`), using **13.8% fewer fresh input tokens**,
    finishing **21.8% faster** with fewer stalls (2 vs 5), cutting idle non-Omarchy prompt
    overhead by **34.3%** (canary run 220), and tying `stock` at 17/17 (100%) on both
    general-Linux controls. Caveats: several benches repeat across the three iterations, only
    one model family has been tested so far, and `tdos` spent more fresh tokens on one control
    bench (`linux-agentic-deep-triage`).
  - **Upstream `omarchy/SKILL.md` baseline (runs 1 to 46):** lifts Omarchy chat tasks by 22.6
    to 28.8 points on four cloud models while controls stay flat, and shows no lift on the
    headless agentic lane at n=31 (`+0.2 pt` DiD, `p = 0.98`).
  - **Omarchy 4.6's seven `stock` skills vs `none` (runs 136 to 219):** raised checks passed
    on `omarchy-agentic-stock-skills` in all 10 counted typed series across five model builds.

  Every figure, chart, and withdrawn run is published on the
  [results page](https://techluddite.github.io/opinionated-omarchy/results.html).

## Reading order

| What | Where |
| --- | --- |
| The `this-device-and-os` skill and `tdos` CLI | [opinionated-omarchy/README.md](opinionated-omarchy/README.md) |
| Every measured figure, and where it fails | [skillbench/RESULTS.md](skillbench/RESULTS.md) |
| The bench and its limits | [skillbench/README.md](skillbench/README.md) |
| The corpus, its schema and its trust model | [research/README.md](research/README.md) |
| Which local models can drive an agent loop | [skillbench/MODELS.md](skillbench/MODELS.md) |
| The cloud gateway, and how a run silently corrupts | [skillbench/ZEN.md](skillbench/ZEN.md) |
| Post-mortems | [writeups/](writeups/) |
| What we sent upstream, and what we chose not to | [writeups/upstream/README.md](writeups/upstream/README.md) |
| Every session, including the dead ends | [JOURNAL.md](JOURNAL.md) |
| Orientation for an agent picking this up | [CLAUDE.md](CLAUDE.md) |

## Licence

MIT, © 2026 TechLuddite. The two vendored upstream skills, [omarchy/](omarchy/) and
[diagnose-crash/](diagnose-crash/), are MIT © David Heinemeier Hansson and redistributed
unmodified. Omarchy Font is MIT © 2026 Mark Cuda and Departure Mono is SIL OFL 1.1
© 2022–2024 Helena Zhang. Both are named under Credits above. All of it is in
[NOTICE](NOTICE).

The corpus is research, not a warranty. Anything touching pacman, the bootloader, initramfs
or partitions deserves a look at the cited source before it runs as root.
