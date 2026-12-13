# opinionated-omarchy: the skill this repo exists to produce

This directory holds **`this-device-and-os`**, the unified skill pack that makes the [research corpus](../research/), Omarchy 4.6's seven retooled stock skills, and per-machine `this-device` overrides searchable through one dual-database CLI (`tdos`). For the user-facing overview, CLI table, and benchmark summary, read [README.md](README.md), which the site generator publishes as `skill.html`.

## Layout

```
opinionated-omarchy/
  README.md                        public skill guide (rendered to docs/skill.html)
  CLAUDE.md                        design invariants, provenance rules, and test bar
  build_upstream.py                builds upstream.db and retools stock skill docs for tdos
  install.sh                       reversible user installer (~/.agents/skills + ~/.local/bin/tdos)
  tests/
    run.sh                         runs the tdos unit suite
    test_tdos.py                   13 unit tests (FTS5, retooling, routers, aliases, installer, overrides)
  this-device-and-os/
    SKILL.md                       core OS/device router skill (569 B frontmatter, 4,438 B body)
    scripts/tdos                   zero-dependency Python 3 dual-DB CLI (mode 755)
    data/upstream.db               DERIVED read-only SQLite FTS5 index (gitignored)
  routers/
    omarchy-make-game/SKILL.md     task-named action-card stub routing into tdos
    omarchy-make-app/SKILL.md      task-named action-card stub routing into tdos
    omarchy-make-plugin/SKILL.md   task-named action-card stub routing into tdos
    omarchy-make-theme/SKILL.md    task-named action-card stub routing into tdos
    omarchy-diagnose-crash/SKILL.md task-named action-card stub routing into tdos
    omarchy-contribute/SKILL.md    task-named action-card stub routing into tdos
```

## Retrieval architecture, settled 2026-09-03 and implemented 2026-12-11

Three measurements closed the alternative designs. Do not re-derive these:

1. **Per-category files do not fit.** Eleven of the thirteen `research/docs/*.md` pages already exceeded a 32K context window at 492 records, and the corpus now holds **790 records** across 13 categories. Records are stored individually in SQLite and fetched one by one via `tdos get`.
2. **No preloaded index.** A one-line-per-record index costs over 10k tokens before the model reads a prompt. `this-device-and-os/SKILL.md` (5,015 bytes) plus the six task-named router stubs under `routers/` carry 3,186 bytes of combined frontmatter (against 4,659 bytes for stock Omarchy) while keeping 1:1 skill-name triggering for smaller local models.
3. **FTS5 + bm25 beats grep.** Unranked grep over this corpus returns dozens of hits for broad terms like `boot` or `audio`. `upstream.db` indexes corpus records and all 117 retooled stock skill sections in SQLite FTS5 with bm25 ranking, using only Python 3 stdlib `sqlite3`.

### Dual-DB split (`upstream.db` + `local.db`)

- `upstream.db` (11.1 MiB, `DELETE` journal mode so read-only mounts never need WAL files) is built by `build_upstream.py` from `research/data/problems.jsonl` plus the seven Omarchy 4.6.0-1 stock skills and their 3 embedded assets (`omarchy-make-app/scaffold`, `omarchy-make-app/templates.md`, and `omarchy-make-game/template.html`). `build_upstream.py` retools all 16 embedded markdown docs so every sibling link, `$SKILL_DIR` asset copy, and cross-skill path points to live `tdos` commands.
- `local.db` lives in `~/.local/share/this-device-and-os/` and rebuilds automatically from the append-only `local.jsonl` beside it whenever `local.jsonl` changes. It stores `override`, `device`, and `logbook` rows. Active `override` entries always print above upstream skill and corpus results.

## Provenance rules (non-negotiable)

The corpus carries per-record provenance across all **790 records** (`169` `ok`, `621` `corrected`, `0` `unaudited`, `308` with `cause_reconciled`, and `2,443` unique cited sources):

- **`tdos get` must never flatten provenance.** Every returned record keeps `audit_status`, `checked_against`, `cause_reconciled`, and `danger` warnings visible. Default output truncates `audit_note` past 360 characters for context hygiene while keeping the warning intact, and `-v` returns the complete audit note and source list.
- **`audit_status: ok` still means "checked against its sources", not guaranteed true on every install.** Anything touching pacman, bootloaders, initramfs, or partitions still requires checking the cited source before running as root.
- **Keep `../omarchy/SKILL.md` byte-identical.** The chat-lane baseline (+29.3 pt) and the stock-vs-none typed baseline stay pinned against the unmodified upstream files.

## What it beat, and how it is tested

`skillbench/skills.yaml` pins `this-device-and-os` with both `SKILL.md` and its binary/script assets (`scripts/tdos`, `data/upstream.db`) so any change to the script or database moves the bundle SHA and forces a fresh run.

Head-to-head runs on 2026-12-12 (`inkling-2-mini-iq3s-131k-low@pi`, `stock` vs `skill:this-device-and-os` running simultaneously on two RTX 3090 GPUs, runs 222 to 236 excluding pre-fix run 221 and one 0/0 restore race in run 236):

- **60 paired Omarchy cases (13 counted runs, 3 iterations):** `369/379` (97.4%) vs `355/379` (93.7%), mean paired lift **+4.21 pt** (`p = 0.043`, 13 better, 42 tied, 5 worse), **-13.8%** fresh input tokens, **-21.8%** total case latency, 2 stalls/timeouts vs 5.
- **Controls (runs 227 and 228, 5 tasks):** `17/17` (100%) on both arms.
- **Idle non-Omarchy canary (run 220):** `2,604` vs `3,964` fresh input tokens (**-34.3%**).

Caveats: iterations 1, 2, and 3 share several benches across iterations so the 60 pooled pairs are not all distinct tasks, and runs 222 to 236 measure one model family (`inkling-2-mini-iq3s-131k-low@pi`) on the typed agentic lane. See [../skillbench/RESULTS.md](../skillbench/RESULTS.md) for the per-iteration breakdown and every failure detail.

## Commands

```sh
cd opinionated-omarchy
python3 build_upstream.py        # rebuild data/upstream.db from corpus + installed stock skills
./tests/run.sh                   # run the 13 tdos unit tests
./install.sh                     # link skill pack into user agent dirs + ~/.local/bin/tdos
```
