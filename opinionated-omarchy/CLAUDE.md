# opinionated-omarchy: the skill this repo exists to produce

This directory holds **`this-device-and-os`**, the unified skill pack that makes the [research corpus](../research/), Omarchy 4.6's seven retooled stock skills, vendored Luddite Scout (`S1` to `S7` static security review), and per-machine `this-device` overrides searchable through one dual-database CLI (`tdos`). For the user-facing overview, CLI table, and benchmark summary, read [README.md](README.md), which the site generator publishes as `skill.html`.

## Layout

```
opinionated-omarchy/
  README.md                        public skill guide (rendered to docs/skill.html)
  CLAUDE.md                        design invariants, provenance rules, and test bar
  build_upstream.py                builds upstream.db and retools stock skill docs for tdos
  install.sh                       reversible user installer (~/.agents/skills + ~/.local/bin/tdos)
  tests/
    run.sh                         runs the tdos unit suite
    test_tdos.py                   14 unit tests (FTS5, retooling, routers, aliases, Luddite Scout, installer, overrides)
  this-device-and-os/
    SKILL.md                       core OS/device router skill (569 B frontmatter, 4,652 B body)
    scripts/tdos                   zero-dependency Python 3 dual-DB CLI (mode 755)
    data/upstream.db               DERIVED read-only SQLite FTS5 index (gitignored)
  vendor/
    luddite-scout/                 pinned TechLuddite/Luddite-Scout v0.4.0 binary, LICENSE, SKILL.md, checks.md
  routers/
    omarchy-make-game/SKILL.md     task-named action-card stub routing into tdos
    omarchy-make-app/SKILL.md      task-named action-card stub routing into tdos
    omarchy-make-plugin/SKILL.md   task-named action-card stub routing into tdos
    omarchy-make-theme/SKILL.md    task-named action-card stub routing into tdos
    omarchy-diagnose-crash/SKILL.md task-named action-card stub routing into tdos
    omarchy-contribute/SKILL.md    task-named action-card stub routing into tdos
    luddite-scout/SKILL.md         task-named action-card stub routing into tdos scout
```

## Retrieval architecture, settled 2026-09-03 and implemented 2026-12-11

Three measurements closed the alternative designs. Do not re-derive these:

1. **Per-category files do not fit.** Eleven of the thirteen `research/docs/*.md` pages already exceeded a 32K context window at 492 records, and the corpus now holds **790 records** across 13 categories. Records are stored individually in SQLite and fetched one by one via `tdos get`.
2. **No preloaded index.** A one-line-per-record index costs over 10k tokens before the model reads a prompt. `this-device-and-os/SKILL.md` (5,229 bytes) plus the seven task-named router stubs under `routers/` carry 3,613 bytes of combined frontmatter (against 4,659 bytes for stock Omarchy) while keeping 1:1 skill-name triggering for smaller local models.
3. **FTS5 + bm25 beats grep.** Unranked grep over this corpus returns dozens of hits for broad terms like `boot` or `audio`. `upstream.db` indexes corpus records and all 126 retooled skill sections in SQLite FTS5 with bm25 ranking, using only Python 3 stdlib `sqlite3`.

### Dual-DB split (`upstream.db` + `local.db`)

- `upstream.db` (11.2 MiB, `DELETE` journal mode so read-only mounts never need WAL files) is built by `build_upstream.py` from `research/data/problems.jsonl`, the seven Omarchy 4.6.0-1 stock skills, vendored `luddite-scout` (v0.4.0, SHA-256 verified), and 4 embedded assets (`omarchy-make-app/scaffold`, `omarchy-make-app/templates.md`, `omarchy-make-game/template.html`, and `luddite-scout/scout`). `build_upstream.py` retools all embedded stock markdown docs so every sibling link, `$SKILL_DIR` asset copy, and cross-skill path points to live `tdos` commands.
- `local.db` lives in `~/.local/share/this-device-and-os/` and rebuilds automatically from the append-only `local.jsonl` beside it whenever `local.jsonl` changes. It stores `override`, `device`, and `logbook` rows. Active `override` entries always print above upstream skill and corpus results.

## Provenance rules (non-negotiable)

The corpus carries per-record provenance across all **790 records** (`169` `ok`, `621` `corrected`, `0` `unaudited`, `308` with `cause_reconciled`, and `2,443` unique cited sources):

- **`tdos get` must never flatten provenance.** Every returned record keeps `audit_status`, `checked_against`, `cause_reconciled`, and `danger` warnings visible. Default output truncates `audit_note` past 360 characters for context hygiene while keeping the warning intact, and `-v` returns the complete audit note and source list.
- **`audit_status: ok` still means "checked against its sources", not guaranteed true on every install.** Anything touching pacman, bootloaders, initramfs, or partitions still requires checking the cited source before running as root.
- **Keep `../omarchy/SKILL.md` byte-identical.** The chat-lane baseline (+29.3 pt) and the stock-vs-none typed baseline stay pinned against the unmodified upstream files.

## What it beat, and how it is tested

`skillbench/skills.yaml` pins `this-device-and-os` with both `SKILL.md` and its binary/script assets (`scripts/tdos`, `data/upstream.db`) so any change to the script or database moves the bundle SHA and forces a fresh run.

Head-to-head replication on 2026-12-13/14 across **all 9 local models** on all 12 typed agentic benches (108 counted model-benches, runs 266 to 366, finalized v2 7-router pack):

- **350 paired Omarchy tasks (10 benches x 9 models):** `1,964/2,226` (88.2%) vs `1,857/2,226` (83.4%), **8/9 models positive**, mean paired lift **+5.32 pt** (`p = 0.00005`, 96 better, 210 tied, 44 worse, 6/9 models individually `p < 0.05`), **-25.2%** fresh input tokens (-28.6% total prompt tokens), **10.9% faster** wall time, 18 stalls/errors vs 27, and **7/9 models** tied or beat stock on `omarchy-agentic-stock-skills`.
- **Controls (2 benches x 9 models, 45 tasks):** `139/153` (90.8%) vs `134/153` (87.6%).
- **Idle non-Omarchy canaries:** `-34.3%` fresh tokens on v1 single-file Inkling (run 220) and `-38.2%` prompt tokens on v2 7-router Gemma 4 26B (run 270).

Initial Inkling v1 campaign (2026-12-12, runs 222 to 236, 60 paired tasks): `369/379` (97.4%) vs `355/379` (93.7%, `+4.21 pt`, `p = 0.043`). See [../skillbench/RESULTS.md](../skillbench/RESULTS.md) for every per-model table, chart, and caveat (including `nemotron-3.5-bolt-e4b-64k` at `-2.4 pt`).

## Commands

```sh
cd opinionated-omarchy
python3 build_upstream.py        # rebuild data/upstream.db from corpus + installed stock skills
./tests/run.sh                   # run the 14 tdos unit tests
./install.sh                     # link skill pack into user agent dirs + ~/.local/bin/tdos
```
