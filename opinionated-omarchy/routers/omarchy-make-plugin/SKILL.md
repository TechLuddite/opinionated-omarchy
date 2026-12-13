---
name: omarchy-make-plugin
description: >
  Create an Omarchy Quickshell QML plugin (bar widget, popup card, or panel) in
  ~/.config/omarchy/plugins/<username>.<name>/ with manifest.json and QML following the theme,
  motion, and i18n. Read SKILL.md and run `tdos skill omarchy-make-plugin` first (never configure
  Waybar), validate with `omarchy plugin validate <dir>` and `omarchy agent look plugin <dir>`,
  and enable the plugin ID in ~/.config/omarchy/shell.json.
---

# Make a Shell Plugin (via tdos)

Let `TDOS` be `<skill-dir>/../this-device-and-os/scripts/tdos` (or `tdos` if installed in `PATH`).

1. Run `"$TDOS" skill omarchy-make-plugin` first to load the exact Quickshell QML schema, `manifest.json` format, theming, motion, and i18n rules plus any active device overrides (never configure Waybar or edit `/usr/share/omarchy`).
2. Validate the plugin with `omarchy plugin validate <dir>` and `omarchy agent look plugin <dir>`, then add its ID to `~/.config/omarchy/shell.json`.
