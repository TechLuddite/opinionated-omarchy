---
name: omarchy-make-app
description: >
  Build a C++ and Qt Quick Omarchy desktop app with CMake, offscreen tests (`bin/test`), desktop
  entry, and PKGBUILD. Read SKILL.md and run `tdos skill omarchy-make-app` first, generate starter
  files in an empty project dir with `tdos scaffold <name> "<Display Name>"`, check `tdos skill
  omarchy-make-app patterns` for multi-pane layouts, and verify with `bin/test` (never run
  `./build/<app>` in foreground).
---

# Make a Desktop App (via tdos)

Let `TDOS` be `<skill-dir>/../this-device-and-os/scripts/tdos` (or `tdos` if installed in `PATH`).

1. Run `"$TDOS" skill omarchy-make-app` first to load the Omarchy C++/Qt Quick architecture, shortcuts, theming, testing, and packaging rules plus any active device overrides.
2. In an empty project directory, generate the starter project with `"$TDOS" scaffold <name> "<Display Name>"` (never retype starter files or look in `/usr/share/omarchy`). Fetch single templates with `"$TDOS" skill omarchy-make-app templates <file>` and two-pane layouts with `"$TDOS" skill omarchy-make-app patterns`.
3. Verify with `bin/test` and never run `./build/<app>` in the foreground of a shell turn.
