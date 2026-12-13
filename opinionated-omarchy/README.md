# this-device-and-os: the Opinionated Omarchy skill

One thin router skill backed by a dual SQLite FTS5 knowledge engine (`tdos`), replacing the seven stock Omarchy 4.6 skills while adding ranked retrieval over all 790 troubleshooting corpus records, persistent per-machine overrides, hardware discovery snapshots, and a sysadmin logbook.

## Unified skill pack (one engine, seven lean entrypoints)

Omarchy 4.6 installs seven separate agent skills into `/usr/share/omarchy/default/agents/skills/` (`omarchy`, `omarchy-contribute`, `omarchy-diagnose-crash`, `omarchy-make-app`, `omarchy-make-game`, `omarchy-make-plugin`, and `omarchy-make-theme`). Their combined YAML frontmatter is 4,659 bytes, paid on every turn of every session even when the prompt has nothing to do with Omarchy. None of those seven skills covers the 790-record troubleshooting corpus, and none carries local device overrides or a durable log of machine changes.

`this-device-and-os` replaces the stock `omarchy` skill with one core router (`569` bytes of frontmatter, `4,438` bytes of body) and pairs it with six compact action-card router stubs under `routers/` (`omarchy-make-game`, `omarchy-make-app`, `omarchy-make-plugin`, `omarchy-make-theme`, `omarchy-diagnose-crash`, and `omarchy-contribute`). Combined frontmatter is 3,186 bytes (`-31.6%` smaller than stock), all seven route into the same `tdos` dual-database CLI so local overrides apply everywhere, and `build_upstream.py` retools all 16 embedded stock markdown docs so no stale `$SKILL_DIR` or `/usr/share/omarchy/default/agents/skills/` paths remain.

In real `pi 1.8.0` idle canaries (non-Omarchy prompts), the pack stayed quiet and cut fresh input tokens by `-34.3%` on single-file Inkling (run 220) and `-38.2%` on the 7-router pack with Gemma 4 26B (run 270).

## Dual-database architecture

`tdos` is a zero-dependency Python 3 stdlib CLI (`scripts/tdos`) that queries two SQLite FTS5 databases at once:

| Database | Location | Lifecycle | Contents |
| --- | --- | --- | --- |
| `upstream.db` | `<skill-dir>/data/upstream.db` (11.1 MiB, read-only) | Rebuilt by `build_upstream.py` when the corpus or stock skills change | All 790 corpus records with provenance fields, all 7 Omarchy 4.6.0-1 stock skills (16 docs, 117 FTS5 sections), and 3 embedded scaffold/template assets |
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
| Unpack embedded app scaffold or game template | `tdos scaffold <name> "<Display Name>"` or `tdos asset <key> <dest>` |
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
./install.sh            # links this-device-and-os + 6 routers into user agent skill dirs and ~/.local/bin/tdos
./install.sh --uninstall # restores stock Omarchy skill links
```

`build_upstream.py` pins the database to `DELETE` journal mode so `upstream.db` opens cleanly on read-only mounts without WAL sidecar files.

## What the head-to-head bench measured

On 2026-12-12, `skill:this-device-and-os` was tested head to head against Omarchy 4.6's seven `stock` skills on the same model (`inkling-2-mini-iq3s-131k-low@pi`), running both arms at the same time on two RTX 3090 GPUs (runs 221 to 236, banked in [skillbench/results/](../skillbench/results/)). Across 60 paired Omarchy tasks spanning 13 counted runs (3 iterations across 10 Omarchy benches, excluding pre-fix run 221 and one 0/0 VM restore race in run 236):

- **Machine-state checks:** `this-device-and-os` passed 369/379 checks (97.4%) against `stock` at 355/379 (93.7%), a mean paired lift of **+4.21 percentage points** (13 tasks better, 42 tied, 5 worse, two-sided sign-flip `p = 0.043`).
- **Active context and speed:** `this-device-and-os` used **13.8% fewer fresh input tokens** (562,856 against 653,026) and finished **21.8% faster** (8,483 s against 10,842 s), with 2 stalls or timeouts against 5 on `stock`.
- **Idle overhead:** `-34.3%` fresh input tokens on a non-Omarchy prompt (run 220, not exported because canary runs stay out of `results/`).
- **Controls:** 17/17 checks (100%) on both arms across `linux-agentic-triage` and `linux-agentic-deep-triage` (runs 227 and 228). On `linux-agentic-deep-triage`, `this-device-and-os` spent 8,498 more fresh tokens than `stock` while still finishing at full marks.

Full per-run tables, charts, excluded runs, and caveats are on the [bench results page](../skillbench/RESULTS.md).
