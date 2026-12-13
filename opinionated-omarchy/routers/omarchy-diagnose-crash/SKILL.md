---
name: omarchy-diagnose-crash
description: >
  Diagnose program crashes, segfaults, SIGABRT, and core dumps using systemd-coredump
  (`coredumpctl list`, `coredumpctl info <pid>`, and non-interactive `coredumpctl debug <pid>
  --debugger-arguments="-batch -ex bt"` plus journalctl). Read SKILL.md and run
  `tdos skill omarchy-diagnose-crash` first for symbolization and upstream reporting steps.
---

# Diagnose a Crash (via tdos)

Let `TDOS` be `<skill-dir>/../this-device-and-os/scripts/tdos` (or `tdos` if installed in `PATH`).

1. Run `"$TDOS" skill omarchy-diagnose-crash` first so you use the exact `coredumpctl` and non-interactive `gdb` batch flags, debuginfod/symbolization workflow, and active device overrides.
2. If the root cause is an Omarchy bug to report upstream, run `"$TDOS" skill omarchy-contribute`.
