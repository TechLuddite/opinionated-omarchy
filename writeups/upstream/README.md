# Upstream work: the catalog

One place that lists everything this project has sent upstream, withheld, retracted or is still
weighing. The files beside this one hold the text of each post. This file says what exists and
where each item stands.

The rules for what gets posted, and how it is checked first, are in `CLAUDE.md` under
"Contributing upstream". Three of them shape this catalog:

- The operator decides what is posted. A candidate listed here is not a post and not a draft.
- A draft is committed to this directory only after it has been posted, or withheld on purpose.
  So a file here is either public upstream already or deliberately absent, like item 05.
- Anything with a security angle goes through the private channel and is not described here.

## Posted

Each row is a file in this directory. The target and the date come from the file itself. Rows
with no date were posted in September 2026 and their files do not record the day: the journal
does.

| Item | Kind | Target | Posted |
| --- | --- | --- | --- |
| `02-comment-on-7866-haswell-falls-through.md` | comment | omacom/omarchy#7866 | date not in the file |
| `03-comment-on-8471-resume-hook-ordering.md` | comment | omacom/omarchy#8471 | date not in the file |
| `03b-comment-on-10375-ask-for-logs.md` | comment | omacom/omarchy#10375 | date not in the file |
| `03c-comment-on-pr-8888.md` | review comment | omacom/omarchy PR 8888 | date not in the file |
| `04-issue-update-free-space-ignores-esp.md` | issue | omacom/omarchy | date not in the file |
| `06-reply-on-11821-after-devYRPauli.md` | reply | omacom/omarchy#11821 | date not in the file |
| `07-reply-on-10375-retracting-the-grep.md` | reply, a correction to our own earlier comment | omacom/omarchy#10375 | date not in the file |
| `08-issue-gum-1172-confirm-sigterm.md` | issue | charmbracelet/gum#1172 | 2026-10-19 |
| `09-comment-on-12392-580xx.md` | comment | omacom/omarchy#12392 | 2026-10-19 |
| `10-comment-on-17705-stable-mirror.md` | comment | omacom/omarchy#17705 | 2026-11-05 |
| `11-comment-on-17525-new-defaults.md` | comment | omacom/omarchy#17525 | 2026-11-05 |

## Withheld

| Item | Why |
| --- | --- |
| `05-WITHHELD.md` | A security report, filed through upstream's private channel. Its text is not in this repository. |

## Decided against

Findings that were weighed and not posted. The reasoning for each is in `JOURNAL.md`, in the
session of 2026-10-19.

| Finding | Why not |
| --- | --- |
| U1: `omarchy-theme-set` kills a headless `opencode run` with SIGUSR2 | Did not clear the bar. opencode 2.x from Omarchy's own install is not affected. |
| U2: `omarchy update -y` hangs on the orphan and reboot prompts | Already fixed on `quattro` when checked. |
| U5: a migration overwrites the only `pacman.conf` backup | It had already run on every machine, so a report could not help anyone. |
| U6: a user's custom-repo hook now ranks below `[omarchy]` | Raised by a reviewer before the change merged. |

## Retracted before posting

Kept so nobody re-derives it.

| Finding | What it really was |
| --- | --- |
| "Updating to 4.6.0-rc2 leaves a UEFI VM unable to boot" (2026-11-30) | Ours. `tools/clone-test-vm.sh` gave each clone a new machine id, which left a stale default boot entry carrying the previous kernel image's hash. Limine was waiting at a hash-mismatch prompt. The release candidate boots. Nothing was posted. |

## Candidates

Observed while running the typed bench on 2026-11-30 and 2026-12-01. None has had a fresh check
of the tracker, none is reduced to a minimal case unless it says so, and none is drafted. Each
needs the three questions in `CLAUDE.md` answered before it moves.

| Id | Observation | Project | Seen | What it needs first |
| --- | --- | --- | --- | --- |
| C1 | A `monitors.lua` that calls `hl.get_monitors()` while the config loads freezes Hyprland on `hyprctl reload`. The compositor then answers `hyprctl version` and hangs on `hyprctl monitors`. | Hyprland | Three times on one VM, Hyprland as shipped with Omarchy 4.5.0-3. The file is `research/raw/hyprland-reload-freeze-monitors.lua`. | Reduce it to the line that does it. Confirm on a second machine. Check whether config code may call that function at all. |
| C2 | With `quiet: yes` in `limine.conf`, Limine's "hash does not match, press Y to continue" prompt is not shown, so a machine waiting for a key looks dead at the firmware. | Omarchy's Limine configuration | Two VMs, 4.6.0rc2-1 | Read how Omarchy sets `quiet` and `hash_mismatch_panic`. Decide whether a stale entry can arise on a real install, or only on a clone. |
| C3 | `omarchy update -y` aborted when one small package timed out on `rc-mirror.omarchy.org` after ten seconds. The system packages were already upgraded and the machine had not rebooted, so it was left on new packages and the old running kernel. A second run completed the step. | Omarchy | Once, 4.5.0-3 to 4.6.0rc2-1 on the `rc` channel | See whether it repeats. Read which step retries and which does not. |
| C4 | `wtype -` drops every character that first appears after its first chunk of stdin, at 12 ms and 30 ms per key alike. Passing the same text as an argument types it exactly. | wtype 0.4 | Every time, two VMs | Read wtype's stdin path and confirm the keymap is built once. Check its tracker. |
| C5 | Changing the screen mode with `hyprctl eval 'hl.monitor(...)'` while `omarchy-theme-set` was still switching hung Hyprland. | Hyprland or Omarchy | Once | Reproduce it. One occurrence is not a report. |
| C6 | After the directory holding `~/.local/state/omarchy/indicators/stay-awake` is replaced, the shell stops seeing that file. `omarchy-shell idle status` reports stay-awake false while the file exists, and the machine locks on its idle timer. `omarchy-shell idle disable` corrects it. | Omarchy shell | Once, on one VM, 4.5.0-3 | Reproduce with a plain `rm -rf` and recreate. Few users replace that directory, so count who it could reach. |
| C7 | Restoring the packaged `shell.json` over the user's copy re-enables the idle lock, and the shell repaints a different wallpaper while the theme state still names the previous theme. | Omarchy shell | Each time the idle-lock bench seed ran | Probably working as designed. Worth a corpus record more than a report. |

## How to add to this file

Add a candidate the day it is seen, with where it was seen and what it still needs. Move it to
"Posted" with its file when the operator has it posted, to "Decided against" with the reason
when it does not clear the bar, or to "Retracted before posting" when it turns out to be ours.
Never delete a row.
