---
name: omarchy-contribute
description: >
  Report an Omarchy bug, route to Issues vs Discussions vs Discord, gather required diagnostics
  (Omarchy version, kernel, CPU, GPU, display, logs), search duplicates with gh, or open a PR to
  omacom/omarchy. Read SKILL.md and run `tdos skill omarchy-contribute` first and check
  `tdos context` for local overrides.
---

# Contribute or Report an Omarchy Bug (via tdos)

Let `TDOS` be `<skill-dir>/../this-device-and-os/scripts/tdos` (or `tdos` if installed in `PATH`).

1. Run `"$TDOS" skill omarchy-contribute` first to load the routing rules (issue vs Discussions vs Discord), required hardware/OS diagnostics (Omarchy version, kernel, CPU, GPU), duplicate search, and PR workflow plus any active device overrides.
2. Check `"$TDOS" context` before gathering or editing system diagnostics so machine-specific overrides are respected.
