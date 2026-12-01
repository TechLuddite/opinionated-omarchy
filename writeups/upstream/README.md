# Upstream work: the catalog

This file lists everything this project has sent upstream, where each thread stands, what was
decided against, what was retracted, and the candidates still being weighed. The files beside it
hold the text of each post. The rules for what gets posted, and how it is checked and reviewed
first, are in `CLAUDE.md` under "Contributing upstream", including the rule that a draft is
committed here only after it has been posted or withheld on purpose.

Conventions:

- Dates of posts and thread events are UTC, taken from GitHub. `JOURNAL.md` records dates in
  Pacific time, which is why a few differ by a day: 08 and 09 went out on 2026-10-20 UTC, which the
  journal records as 2026-10-19. The Decided, Retracted and First seen dates in sections 3 to 5
  come from the journal and are Pacific time.
- Scope is this project. Upstream work is kept with the project the discovery came from, so
  posts from the same account that came out of other projects are not listed here, even on the
  same upstream repository.
- Ids are permanent. A row is never deleted. A candidate that resolves keeps its id and its row,
  and its Outcome names where it went.
- "Checked" is the date someone last read the thread with `gh api`.
- Anything with a security angle goes through the private channel described in `CLAUDE.md` and is
  not listed here.

## 1. Posts

One row per post from the TechLuddite account. These facts do not change once written. A post
with no file in this directory takes the next free number.

| Id | Thread | Our post | Kind | Posted (UTC) | File | Origin |
| --- | --- | --- | --- | --- | --- | --- |
| 02 | [omacom/omarchy#7866](https://github.com/omacom/omarchy/issues/7866) | [#issuecomment-5646799734](https://github.com/omacom/omarchy/issues/7866#issuecomment-5646799734) | comment | 2026-09-12 15:23 | `02-comment-on-7866-haswell-falls-through.md` | Session of 2026-09-14/15 |
| 03 | [omacom/omarchy#8471](https://github.com/omacom/omarchy/issues/8471) | [#issuecomment-5667430046](https://github.com/omacom/omarchy/issues/8471#issuecomment-5667430046) | comment | 2026-09-14 16:42 | `03-comment-on-8471-resume-hook-ordering.md` | Session of 2026-09-14/15 |
| 03b | [omacom/omarchy#10375](https://github.com/omacom/omarchy/issues/10375) | [#issuecomment-5667432448](https://github.com/omacom/omarchy/issues/10375#issuecomment-5667432448) | comment | 2026-09-14 16:43 | `03b-comment-on-10375-ask-for-logs.md` | Session of 2026-09-14/15 |
| 03c | [omacom/omarchy PR #8888](https://github.com/omacom/omarchy/pull/8888) | [#issuecomment-5667435469](https://github.com/omacom/omarchy/pull/8888#issuecomment-5667435469) | comment on a pull request | 2026-09-14 16:43 | `03c-comment-on-pr-8888.md` | Session of 2026-09-14/15 |
| 04 | [omacom/omarchy#11821](https://github.com/omacom/omarchy/issues/11821), our issue | opened | issue | 2026-09-14 16:43 | `04-issue-update-free-space-ignores-esp.md` | Session of 2026-09-14/15 |
| 05 | not listed | not listed | not listed | not listed | `05-WITHHELD.md` | Its text is not in this repository. See the file. |
| 06 | [omacom/omarchy#11821](https://github.com/omacom/omarchy/issues/11821) | [#issuecomment-5675799249](https://github.com/omacom/omarchy/issues/11821#issuecomment-5675799249) | comment | 2026-09-15 06:29 | `06-reply-on-11821-after-devYRPauli.md` | Session of 2026-09-14/15 |
| 07 | [omacom/omarchy#10375](https://github.com/omacom/omarchy/issues/10375) | [#issuecomment-5675861795](https://github.com/omacom/omarchy/issues/10375#issuecomment-5675861795) | correction of 03b | 2026-09-15 06:34 | `07-reply-on-10375-retracting-the-grep.md` | Session of 2026-09-14/15 |
| 08 | [charmbracelet/gum#1172](https://github.com/charmbracelet/gum/issues/1172), our issue | opened | issue | 2026-10-20 02:30 | `08-issue-gum-1172-confirm-sigterm.md` | U3, Session of 2026-10-18, "Outcome so far (2026-10-19)" |
| 09 | [omacom/omarchy#12392](https://github.com/omacom/omarchy/issues/12392) | [#issuecomment-6282898451](https://github.com/omacom/omarchy/issues/12392#issuecomment-6282898451) | comment | 2026-10-20 03:48 | `09-comment-on-12392-580xx.md` | U4, Session of 2026-10-18, "Outcome so far (2026-10-19)" |
| 10 | [omacom/omarchy#17705](https://github.com/omacom/omarchy/issues/17705) | [#issuecomment-6658716388](https://github.com/omacom/omarchy/issues/17705#issuecomment-6658716388) | comment | 2026-11-05 13:04 | `10-comment-on-17705-stable-mirror.md` | Session of 2026-11-05 |
| 11 | [omacom/omarchy#17525](https://github.com/omacom/omarchy/issues/17525) | [#issuecomment-6658716765](https://github.com/omacom/omarchy/issues/17525#issuecomment-6658716765) | comment | 2026-11-05 13:04 | `11-comment-on-17525-new-defaults.md` | Session of 2026-11-05 |
| 12 | [omacom/omarchy#10375](https://github.com/omacom/omarchy/issues/10375) | [#issuecomment-5672595189](https://github.com/omacom/omarchy/issues/10375#issuecomment-5672595189) | comment, hands the thread to the reporter | 2026-09-15 00:05 | none in this directory | Recorded on 2026-12-01 from GitHub. It sits between 03b and 07 in the thread. |
| 13 | [omacom/omarchy#11821](https://github.com/omacom/omarchy/issues/11821) | [#issuecomment-6180968786](https://github.com/omacom/omarchy/issues/11821#issuecomment-6180968786) | comment, closes our issue as a duplicate of #13355 | 2026-10-14 | none in this directory | Recorded on 2026-12-01 from GitHub |

## 2. Thread status

One row per thread, open threads first. Refresh this table at every check without touching the
Posts table.

| Thread | Our posts | State | Checked | Fix | Next |
| --- | --- | --- | --- | --- | --- |
| [omacom/omarchy#7866](https://github.com/omacom/omarchy/issues/7866) | 02 | open, last updated 2026-10-08 | 2026-12-01 | On 2026-10-08 omarchybot confirmed the Haswell and Sandy Bridge strings match neither branch and named PR #8514 as the fix. The state of #8514 was not checked. | none recorded |
| [omacom/omarchy#8471](https://github.com/omacom/omarchy/issues/8471) | 03 | open, last updated 2026-10-09 | 2026-12-01 | none. On 2026-10-09 omarchybot read the mkinitcpio source and agreed that the hook's position does not change when `resume` runs. | none recorded |
| [charmbracelet/gum#1172](https://github.com/charmbracelet/gum/issues/1172) | 08 | open, last updated 2026-10-20 | 2026-12-01 | [gum PR #1173](https://github.com/charmbracelet/gum/pull/1173) by dailyun, "fix(confirm): reject unanswered graceful termination", says "Fixes #1172" and was open when checked on 2026-12-01. The issue page does not link it. | nothing owed |
| [omacom/omarchy#12392](https://github.com/omacom/omarchy/issues/12392) | 09 | open, last updated 2026-10-23 | 2026-12-01 | On 2026-10-22 Azonnali named prevention PR #16055 (closed) and cleanup PR #16058 (open). | nothing owed |
| [omacom/omarchy#17525](https://github.com/omacom/omarchy/issues/17525) | 11 | open, last updated 2026-11-05 | 2026-12-01 | No reply in the comments. PR #18182 (open) cross-references the issue since 2026-11-08. | nothing owed |
| [omacom/omarchy#10375](https://github.com/omacom/omarchy/issues/10375) | 03b, 12, 07 | closed (completed) 2026-09-21 by bjarneo as a duplicate of #8471 | 2026-12-01 | see #8471 | nothing owed |
| [omacom/omarchy PR #8888](https://github.com/omacom/omarchy/pull/8888) | 03c | closed unmerged 2026-09-24 | 2026-12-01 | The PR author closed it, writing that `resume` runs before root is mounted and the PR was unnecessary. | nothing owed |
| [omacom/omarchy#11821](https://github.com/omacom/omarchy/issues/11821) | 04, 06, 13 | closed (completed) 2026-10-14 by TechLuddite, as a duplicate of #13355 | 2026-12-01 | On 2026-10-13 jandrusk named #13355 and fix PRs #13602, #13462 and #12246. Their states were not checked. | nothing owed |
| [omacom/omarchy#17705](https://github.com/omacom/omarchy/issues/17705) | 10 | closed (completed) 2026-11-07 by omarchybot, last updated 2026-12-01 | 2026-12-01 | omarchybot wrote "fixed in Omarchy 4.6.0". emirb removed the milestone on 2026-12-01. | nothing owed |

## 3. Decided against

Findings weighed and not posted. The Why not column gives the final verdict, and the Evidence
column names the journal entry that holds it.

| Id | Finding | Project | Decided | Why not | Home instead | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| U1 | `omarchy-theme-set` kills a headless `opencode run` with SIGUSR2 | omacom/omarchy | 2026-10-19 | opencode 2.0.32 from Omarchy's mise install runs as `opencode.exe`, so the `killall` matches nothing on a stock 4.0.5 machine, and a bot review on #8004 had posted that on 2026-10-16. The two facts that were new reach few users. | none. The bench runner keeps `trap '' USR2` as insurance. | Session of 2026-10-18, "Outcome so far (2026-10-19)" |
| U2 | `omarchy update -y` hangs on the orphan and reboot prompts | omacom/omarchy | 2026-10-19 | Already fixed on `quattro` by #14428, merged 2026-10-07, so there was nothing to post. The fix was not in v4.0.5. v4.5.0 passes `-y` to the orphan step, and a hop that starts from 4.0.5 still hits #8780. | corpus record `update-y-hangs-orphan-or-reboot-prompt` | Session of 2026-10-18, "Re-checked on 2026-10-19". Session of 2026-11-05, "One trap, again" |
| U5 | A migration overwrites the only `pacman.conf` backup | omacom/omarchy | 2026-10-19 | The 4.0.5 migration has already run on every machine that will run it, so a comment cannot help anyone who has it. Widening #7998 to migrations is a new request with no reported loss behind it. | none recorded | Session of 2026-10-18, "Outcome so far (2026-10-19)" |
| U6 | A user's custom-repo hook now ranks below `[omarchy]` | omacom/omarchy | 2026-10-19 | The 4.0.5 migration keeps a custom `Include` above `[omarchy]`. Demotion happens only on a later `omarchy refresh pacman`, which reaches only users who activated the hook and then switch channel or reinstall, so it is a corpus record and not an issue. | corpus record, not yet confirmed written | Session of 2026-10-18, "Outcome so far (2026-10-19)" |
| D1 | `sudo -v` prompts on the test VMs despite `NOPASSWD: ALL` | omacom/omarchy | 2026-09-19 | Already public upstream as #10352. | `tools/provision-bench-vm.sh` and `CLAUDE.md` "Test VMs" | Session of 2026-09-19, "The VMs, and two more ways a headless `omarchy update` fails" |
| D2 | A migration that installs `fcitx5-table-extra` on older installs | omacom/omarchy | 2026-11-05 | It reverses the decision #15508 records, reinstalls the package for anyone who removed it, works against the opt-in proposal in #17148, and helps only a user who is already told which package to install. Reopen only if a maintainer says on #17525 that older installs should get the full default set. | an uncommitted local branch in a scratch clone | Session of 2026-11-05, "What went upstream, and what did not" |
| D3 | A general step that installs missing default packages | omacom/omarchy | 2026-11-05 | Some defaults depend on a user's choice, #17148 moves the other way, and #15913 already covers provides-aware filtering. The `pacman.log` removal check is the only new part and does not clear the bar on its own. | none | Session of 2026-11-05, "What went upstream, and what did not" |
| D4 | The NVIDIA freeze in #17635 has not shown up on the workstation | omacom/omarchy | 2026-11-08/09 | "It works here" adds nothing to a thread with no comments. | none | Session of 2026-11-08/09 |

## 4. Retracted

| Id | Claim | Retracted | Posted? | What it was | Evidence |
| --- | --- | --- | --- | --- | --- |
| R1 | Updating to 4.6.0-rc2 leaves a UEFI VM unable to boot | 2026-12-01 | no | Ours. `tools/clone-test-vm.sh` gave each clone a new machine id, which left a stale default boot entry carrying the previous kernel image's hash. Limine was waiting at a hash-mismatch prompt. The release candidate boots. | Session of 2026-11-30, "The boot failure was ours, not the release candidate's" |
| R2 | The `grep -i "PM: hibernation"` check in 03b, and the theory that the rebuild rather than the reorder was the fix | 2026-09-15 | yes, publicly, as 07 | The grep cannot match `PM: Image not found`, so it returns nothing on a machine where the hook ran. The rebuild theory fails because the image is rebuilt in the same invocation either way. | `07-reply-on-10375-retracting-the-grep.md`, Session of 2026-09-14/15 |

## 5. Candidates

Observed while running the typed bench on 2026-11-30 and 2026-12-01. None is drafted, and each
needs the three questions in `CLAUDE.md` answered before it moves.

| Id | Observation | Project | First seen | Reproduced | Tracker checked | Next step | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | A `monitors.lua` that calls `hl.get_monitors()` while the config loads freezes Hyprland on `hyprctl reload`. The compositor then answers `hyprctl version` and hangs on `hyprctl monitors`. The file is `research/raw/hyprland-reload-freeze-monitors.lua`. | hyprwm/Hyprland | 2026-11-30, Hyprland as shipped with Omarchy 4.5.0-3 | 3 times, 1 VM. Not reduced to a minimal case. | not yet | Reduce it to the line that does it. Confirm on a second machine. Check whether config code may call that function at all. | open |
| C2 | With `quiet: yes` in `limine.conf`, Limine's "hash does not match, press Y to continue" prompt is not shown, so a machine waiting for a key looks dead at the firmware. | omacom/omarchy, Limine configuration | 2026-12-01, 4.6.0rc2-1 | 2 VMs | not yet | Read how Omarchy sets `quiet` and `hash_mismatch_panic`. Decide whether a stale entry can arise on a real install, or only on a clone. | open |
| C3 | `omarchy update -y` aborted when one small package timed out on `rc-mirror.omarchy.org` after ten seconds. The system packages were already upgraded and the machine had not rebooted, so it was left on new packages and the old running kernel. A second run completed the step. | omacom/omarchy | date not recorded, on the update from 4.5.0-3 to 4.6.0rc2-1 on the `rc` channel | once | not yet | See whether it repeats. Read which step retries and which does not. | open |
| C4 | `wtype -` drops every character that first appears after its first chunk of stdin, at 12 ms and 30 ms per key alike. Passing the same text as an argument types it exactly. | wtype 0.4, repository not yet identified | 2026-11-30 | every time, 2 VMs | not yet | Read wtype's stdin path and confirm the keymap is built once. Check its tracker. | open |
| C5 | Changing the screen mode with `hyprctl eval 'hl.monitor(...)'` while `omarchy-theme-set` was still switching hung Hyprland. | unknown, Hyprland or omacom/omarchy | 2026-11-30, run 59 | Once on purpose on test2, after run 59 lost Hyprland on two VMs. The cause is not confirmed. | not yet | Reproduce it. One occurrence is not a report. | open |
| C6 | After the directory holding `~/.local/state/omarchy/indicators/stay-awake` is replaced, the shell stops seeing that file. `omarchy-shell idle status` reports stay-awake false while the file exists, and the machine locks on its idle timer. `omarchy-shell idle disable` corrects it. | omacom/omarchy, shell | date not recorded, 4.5.0-3 | once, 1 VM | not yet | Reproduce with a plain `rm -rf` and recreate. Few users replace that directory, so count who it could reach. | open |
| C7 | Restoring the packaged `shell.json` over the user's copy re-enables the idle lock, and the shell repaints a different wallpaper while the theme state still names the previous theme. | omacom/omarchy, shell | 2026-11-30 | each time the idle-lock bench seed ran | not yet | Probably working as designed. Worth a corpus record more than a report. | open |
| C8 | A machine whose autologin was set with a drop-in under `/etc/sddm.conf.d/` stops at the login screen after updating to 4.6.0rc2-1, which replaces SDDM with greetd. `omarchy-system-login <user> --autologin` restores it. | Omarchy | 2026-12-01 | once, one VM | not yet | Read what the migration and `omarchy-system-login --from-sddm` carry over, and whether a drop-in file is a supported way to set SDDM autologin. If only the main file is read, this reaches anyone who used a drop-in. | open |

## How to add to this file

- Add a candidate the day it is seen, with where it was seen and what it still needs.
- Record every post from the account in section 1 the day it goes out, including posts made
  without a file here, and add or update its thread in section 2.
- Update section 2 at every check, with the date in the Checked column.
- When a candidate resolves, fill its Outcome: "posted as" a post id, "decided against" with a row
  in section 3, "retracted" with a row in section 4, or "corpus only".
