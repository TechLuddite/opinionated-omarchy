# this-device-and-os: the Opinionated Omarchy skill

One thin router skill backed by a dual SQLite FTS5 knowledge engine (`tdos`), replacing the seven stock Omarchy 4.6 skills while adding ranked retrieval over all 790 troubleshooting corpus records, allowlist-guarded static security review via Luddite Scout (`tdos scout`), persistent per-machine overrides, hardware discovery snapshots, and a sysadmin logbook.

## Unified skill pack (one engine, eight lean entrypoints)

Omarchy 4.6 installs seven separate agent skills into `/usr/share/omarchy/default/agents/skills/` (`omarchy`, `omarchy-contribute`, `omarchy-diagnose-crash`, `omarchy-make-app`, `omarchy-make-game`, `omarchy-make-plugin`, and `omarchy-make-theme`). Their combined YAML frontmatter is 4,659 bytes, paid on every turn of every session even when the prompt has nothing to do with Omarchy. None of those seven skills covers the 790-record troubleshooting corpus, none scans untrusted repos or third-party plugins safely, and none carries local device overrides or a durable log of machine changes.

`this-device-and-os` replaces the stock `omarchy` skill with one core router (`569` bytes of frontmatter, `4,652` bytes of body) and pairs it with seven compact action-card router stubs under `routers/` (`omarchy-make-game`, `omarchy-make-app`, `omarchy-make-plugin`, `omarchy-make-theme`, `omarchy-diagnose-crash`, `omarchy-contribute`, and `luddite-scout`). Combined frontmatter is 3,613 bytes (`-22.5%` smaller than stock even with static security review added), all eight route into the same `tdos` dual-database CLI so local overrides apply everywhere, and `build_upstream.py` retools all embedded stock markdown docs so no stale `$SKILL_DIR` or `/usr/share/omarchy/default/agents/skills/` paths remain.

In real `pi 1.8.0` idle canaries (non-Omarchy prompts), the pack stayed quiet and cut fresh input tokens by `-34.3%` on single-file Inkling (run 220) and `-38.2%` on the 7-router pack with Gemma 4 26B (run 270).

## How TDOS compares

TDOS is a reusable backend pattern (thin YAML routers + zero-dependency Python 3 stdlib CLI + dual SQLite FTS5 databases) that applies to any OS, device, or project knowledge base:

| Dimension | Traditional flat-file skills | Stock Omarchy 4.6 skill pack | TDOS backend (`this-device-and-os`) |
| --- | --- | --- | --- |
| Discovery footprint | Scales linearly as markdown grows | 7 separate `SKILL.md` bundles (`4,659 B`) | 1 core router + 6 action cards (`3,186 B`, `-31.6%`) |
| Retrieval mechanism | Raw file reads into context | Full skill docs + templates read raw | BM25 FTS5 search, `--toc` sections, auto-summarized `>30 KB` docs |
| Corpus coverage | None unless manually pasted | 7 official skills only | All 7 retooled skills + 790 audited troubleshooting records |
| Local machine state | None | None | Append-only `local.jsonl` -> `local.db` (overrides win first, snapshots, logbook) |
| Provenance & danger | Easily stripped or stale | Not tracked | `audit_status`, `checked_against`, `cause_reconciled`, and `danger` preserved on every `tdos get` |
| Runtime dependencies | Harness-dependent | Harness-dependent | Single Python 3 stdlib script + SQLite FTS5, offline, no daemon |

## Dual-database architecture

`tdos` is a zero-dependency Python 3 stdlib CLI (`scripts/tdos`) that queries two SQLite FTS5 databases at once:

| Database | Location | Lifecycle | Contents |
| --- | --- | --- | --- |
| `upstream.db` | `<skill-dir>/data/upstream.db` (11.2 MiB, read-only) | Rebuilt by `build_upstream.py` when the corpus or embedded skills change | All 790 corpus records with provenance fields, all 7 Omarchy 4.6.0-1 stock skills plus vendored `luddite-scout` (18 docs, 126 FTS5 sections), and 4 embedded assets (`scaffold`, `templates.md`, `template.html`, `luddite-scout/scout`) |
| `local.db` | `~/.local/share/this-device-and-os/local.db` | Rebuilt automatically from append-only `local.jsonl` beside it | Machine-specific `override` rules, `device` hardware/OS snapshots, and `logbook` entries recording durable system changes |

Three design rules keep the retrieval fast and honest:

1. **Local overrides win first.** Every `tdos search` and `tdos skill` call checks active `override` rows in `local.db` and prints `[OVERRIDE]` banners ahead of stock guidance or corpus records. A custom kernel, update guard, or device-specific quirk overrides upstream defaults automatically.
2. **Provenance stays attached.** `tdos get <id>` always prints `audit_status`, `checked_against`, `cause_reconciled`, and `danger` warnings alongside the fix. Long audit notes are trimmed to 360 characters by default to protect context budget, and `-v` prints the full audit note and cited source URLs.
3. **Large templates stay out of context until needed.** `tdos skill` summarizes documents larger than 30 KB (such as `omarchy-make-app`'s `templates.md`) with a section index so an agent pulls only the file template it needs instead of dumping the whole document into context. Embedded assets (`omarchy-make-app/scaffold`, `omarchy-make-app/templates.md`, and `omarchy-make-game/template.html`) unpack directly onto disk via `tdos scaffold` and `tdos asset`.

## CLI surface (`tdos`)

| Task | Command |
| --- | --- |
| Active overrides, device notes, and recent logbook | `tdos context` |
| Search stock skills, corpus, and local entries | `tdos search "<symptom or topic>" [--source corpus\|skills\|local]` |
| Read one full corpus record with provenance and danger | `tdos get <slug-or-id> [-v]` |
| Read a stock skill guide or section | `tdos skill <name> [topic] [section]` (`--toc`, `--full`) |
| Unpack embedded app scaffold, game template, or `scout` | `tdos scaffold <name> "<Display Name>"` or `tdos asset <key> <dest>` |
| Static security review of an untrusted repo or plugin (`S1` to `S7`, allowlist-guarded) | `tdos scout --dir <path>` or `tdos scout <owner/repo>` (`--full` for human terminal) |
| Record read-only hardware and OS snapshot | `tdos discover --save` |
| Import a `this-device` folder (for example, handheld or server quirks) | `tdos import-device <dir>` |
| Manage overrides and sysadmin logbook | `tdos override add\|list\|remove` and `tdos log add\|list` |
| Inspect database stats | `tdos stats` |

## Building and testing

`upstream.db` is derived and gitignored, like `research/data/problems.db`. Build it from the corpus and the installed Omarchy 4.6 stock skills (or a snapshot directory via `--skills-dir`), then run the unit suite:

```sh
cd opinionated-omarchy
python3 build_upstream.py
./tests/run.sh
./install.sh            # links this-device-and-os + 7 routers into user agent skill dirs and ~/.local/bin/tdos
./install.sh --uninstall # restores stock Omarchy skill links
```

`build_upstream.py` pins the database to `DELETE` journal mode so `upstream.db` opens cleanly on read-only mounts without WAL sidecar files.

## What the head-to-head bench measured

### 9-model v2 7-router replication (2026-12-13/14, 108 benches)

Across **all nine local models** running all 12 typed agentic benches (10 Omarchy benches plus 2 general-Linux controls, 350 paired Omarchy tasks and 45 paired control tasks, runs 266 to 366, banked in [skillbench/results/](../skillbench/results/)):

- **Machine-state checks:** `this-device-and-os` v2 beat `stock` on **8 of 9 models**, passing **1,964/2,226 (88.2%)** Omarchy checks against `stock` at **1,857/2,226 (83.4%)** (`+5.32 pt` mean paired task lift, two-sided sign-flip `p = 0.00005`, `96` wins / `210` ties / `44` losses). Six of nine models reached individual `p < 0.05` across their 39 distinct tasks (`Inkling 2 Mini Q4_K_XL` `241/248` vs `223/248`, `Inkling 2 Mini IQ3_S` `241/248` vs `225/248`, `Muse Glimmer 30B` `240/248` vs `227/248`, `Qwen 4 35B` `238/248` vs `225/248`, `Qwen 3.8 27B` `237/248` vs `227/248`, `Qwen3-Coder 30B` `194/248` vs `176/248`).
- **Parity on stock's own 7 skills:** **7 of 9 models** tied or beat `stock` on `omarchy-agentic-stock-skills` (`6` won outright, `1` tied).
- **Efficiency and reliability:** `-25.2%` fresh input tokens (`3.35M` vs `4.47M`, `-28.6%` total prompt tokens), `10.9% faster` wall time (`13.7 h` vs `15.4 h`), and `33.3%` fewer stalls or timeouts (`18` vs `27`).
- **Controls and edge-class caveat:** `139/153 (90.8%)` vs `134/153 (87.6%)` on the two general-Linux controls. The only negative model of the nine was the 4B-active `nemotron-3.5-bolt-e4b-64k` (`183/248` vs `189/248`, `-2.4 pt`), which won the OS/corpus benches while cutting fresh tokens by `55.7%` and running `15.0%` faster, but trailed on multi-step maker tasks.

### Initial Inkling v1 campaign (2026-12-12, runs 222 to 236)

On the earlier single-file `this-device-and-os` v1 build (`inkling-2-mini-iq3s-131k-low@pi`, two RTX 3090 GPUs at once, 60 paired Omarchy tasks across 13 counted runs): `369/379 (97.4%)` vs `355/379 (93.7%)` (`+4.21 pt`, `p = 0.043`), `-13.8%` fresh input tokens, `21.8% faster` (`2` stalls vs `5`), `-34.3%` idle canary overhead (run 220), and `17/17 (100%)` on both controls.

Full per-model tables, charts, excluded runs, and caveats are on the [bench results page](../skillbench/RESULTS.md).
