---
name: omarchy-make-theme
description: >
  Create a new Omarchy theme in ~/.config/omarchy/themes/<slug>/ with a full colors.toml palette
  (matching stock keys and mode = "light" or "dark") and 2 to 4 real downloaded wallpapers in
  backgrounds/ (never drawn with ImageMagick). Read SKILL.md and run `tdos skill omarchy-make-theme`
  first, inspect with `omarchy agent look theme`, and apply with `omarchy theme set <slug>`.
---

# Make a Theme (via tdos)

Let `TDOS` be `<skill-dir>/../this-device-and-os/scripts/tdos` (or `tdos` if installed in `PATH`).

1. Run `"$TDOS" skill omarchy-make-theme` first to load the exact `colors.toml` schema, light/dark mode keys, and wallpaper download rules (never draw synthetic wallpapers with ImageMagick) plus any active device overrides.
2. Check the theme with `omarchy agent look theme` and apply it with `omarchy theme set <slug>`.
