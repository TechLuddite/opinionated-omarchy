---
name: this-device-and-os
description: >
  REQUIRED for Omarchy Linux desktop customization, troubleshooting, hardware quirks, local device
  overrides, and sysadmin logbook updates. Replaces the stock omarchy skill, indexes the 790-record
  troubleshooting corpus, and enforces machine overrides via `tdos`. Triggers: Hyprland,
  ~/.config/hypr, ~/.config/omarchy, keybindings, monitors, window rules, bar, dock, fonts,
  terminals, web apps, idle, lock screen, screenshots, updates, pacman, Limine, mkinitcpio,
  snapper, oomd, audio, GPU, device overrides, logbook.
---

# This Device and OS

This skill replaces all seven stock Omarchy skills on this machine. Let `TDOS` be `<skill-dir>/scripts/tdos` (where `<skill-dir>` is the directory containing this `SKILL.md`, or `tdos` if installed in `PATH`).

## Step 1 (mandatory): fetch the matching guide via `tdos` first

Before creating files, writing QML/C++/HTML, changing config, or running diagnostic commands, run the matching `tdos` command below to load the exact Omarchy procedure and templates:

| Task | Command |
| --- | --- |
| Machine overrides, device profile, and recent logbook | `"$TDOS" context` (or `"$TDOS" override list`) |
| Desktop config, Hyprland, bar layout, themes, bindings, idle, updates | `"$TDOS" skill omarchy [topic]` (`hyprland`, `theming`, `shell`, `apps`, `system`, `capture`, `hooks`) |
| New theme and downloaded wallpapers | `"$TDOS" skill omarchy-make-theme` |
| New shell plugin, bar widget, popup, or panel (QML) | `"$TDOS" skill omarchy-make-plugin` |
| New C++ and Qt Quick desktop app | `"$TDOS" skill omarchy-make-app` then `"$TDOS" scaffold <name> "<Display Name>"` (single template: `"$TDOS" skill omarchy-make-app templates <file>`) |
| New three.js browser game in Game Vibes (`~/Games/vibes/`) | `"$TDOS" skill omarchy-make-game` then `"$TDOS" asset omarchy-make-game/template.html ~/Games/vibes/<name>/index.html` |
| Core dump, segfault, or crash diagnosis | `"$TDOS" skill omarchy-diagnose-crash` |
| Upstream bug report, feature request, or PR | `"$TDOS" skill omarchy-contribute` |
| Untrusted repo, PR, or third-party plugin security review | `"$TDOS" scout --dir <path>` or `"$TDOS" scout <owner/repo>` (checks guide: `"$TDOS" skill luddite-scout`) |
| Troubleshooting symptoms, security traps, hardware, boot, pacman, oomd, GPU, audio | `"$TDOS" search "<symptom>"` (or `--category security`) then `"$TDOS" get <id>` |

Never guess paths or invent starter files from memory (such as `waybar`, `theme.toml`, custom Python games, or raw CMake apps): every Omarchy theme, plugin, app, game, crash report, and bug report has a strict schema inside `tdos skill`.

Use `"$TDOS" skill <name> --toc` to browse sections, `"$TDOS" search "<query>" --source corpus` to search only the 790-record corpus, and `"$TDOS" asset --list` to inspect embedded templates and scripts.

## Core Omarchy 4 invariants

- `/usr/share/omarchy` and package-owned drop-ins (such as `/etc/mkinitcpio.conf.d/00-omarchy-hooks.conf`, `omarchy_hooks.conf`, and `/usr/lib/systemd/user/app.slice.d/10-oomd.conf`) are read-only. Put user config under `~/.config/`, custom mkinitcpio overrides in `/etc/mkinitcpio.conf.d/zz-*.conf`, and state under `~/.local/state/omarchy`.
- Dry-test mkinitcpio hooks with `sudo mkinitcpio -k "$(uname -r)" -g /tmp/test.img` instead of `mkinitcpio -P`.
- Hyprland uses Lua (`~/.config/hypr/hyprland.lua` and `hl.*` API). `hyprctl dispatch` evaluates Lua (for example `hl.dsp.exec_cmd("...")`). Never put literal `$HOME` or `$PATH` in `hl.env` or blocking `io.popen` inside a bind callback.
- Never run `pacman -Sy <pkg>` (partial upgrade) or bare `pacman -Syu` (blocked by the ALPM guard). Use `omarchy update` unless a local device override forbids it.
- Never launch interactive GUI binaries or launchers (`./build/<app>`, `omarchy-games-vibes-launch`) in the foreground of a shell turn. Verify apps with `bin/test` and games with `omarchy agent look page`, and background GUI launches with `setsid -f` only if explicitly asked to open a window.
- Local `override` and `device` records in `local.db` always supersede stock Omarchy skills and corpus records.

## Device overrides, provenance, and logbook

- Before any update, package change, kernel or boot change, or config refresh, check `"$TDOS" context` or `"$TDOS" override list`. Both `search` and `skill` print active `[OVERRIDE]` banners first. Follow overrides even when stock guidance says otherwise.
- Corpus records carry `audit_status`, `checked_against`, and `danger` warnings. Never strip or soften those warnings when answering. Verify root commands touching pacman, bootloaders, initramfs, or partitions against the cited source before running them (`tdos get <id> -v` shows full audit notes and source URLs).
- On a new machine, run `"$TDOS" discover --save` to record a read-only hardware and OS snapshot into `local.db`, or `"$TDOS" import-device <dir>` to load a `this-device` folder.
- After completing a durable system change (package installs, driver tweaks, custom units, fixes), record a concise entry with `"$TDOS" log add --title "<what changed>" --body "<files and commands>"` and add machine-specific rules with `"$TDOS" override add`.
