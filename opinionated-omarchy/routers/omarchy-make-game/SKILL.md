---
name: omarchy-make-game
description: >
  Build or edit a single-file three.js browser game in Game Vibes: ~/Games/vibes/<name>/index.html
  (using ../three.min.js) plus icon.svg. Read SKILL.md and run `tdos skill omarchy-make-game` first,
  start new games with `tdos asset omarchy-make-game/template.html ~/Games/vibes/<name>/index.html`
  (or `omarchy-games-vibes-copy <game>` for shipped games), and verify headless with
  `omarchy agent look page <file> --after 1500` (never launch GUI in foreground).
---

# Make a Game (via tdos)

Let `TDOS` be `<skill-dir>/../this-device-and-os/scripts/tdos` (or `tdos` if installed in `PATH`).

1. Run `"$TDOS" skill omarchy-make-game` first to load the full Game Vibes template rules, controls, `icon.svg`, and polish checklist plus any active device overrides.
2. For a new game, extract the embedded starter template with `"$TDOS" asset omarchy-make-game/template.html ~/Games/vibes/<name>/index.html` (never write a Python or pygame game and never copy from `/usr/share/omarchy`). For a shipped game, run `omarchy-games-vibes-copy <game>`.
3. Verify headless with `omarchy agent look page ~/Games/vibes/<name>/index.html --after 1500` and never run `omarchy-games-vibes-launch` in the foreground of a shell turn.
