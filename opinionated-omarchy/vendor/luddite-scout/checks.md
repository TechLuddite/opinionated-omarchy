# Luddite Scout Check Reference (`S1` to `S7`)

Pinned to `TechLuddite/Luddite-Scout` v0.4.0 (`949c34b`, MIT License). `bin/scout` runs nothing from the scanned repository, skips top-level `.git`, never follows symbolic links, and reads only regular files.

## Checks

| Check | Scope | What it detects |
| --- | --- | --- |
| `S1` Repository setup | GitHub repos (`not-applicable` for `--dir`) | Missing security policy, private vulnerability reporting, license, archive/fork status, open pull requests. |
| `S2` Agent instruction files | `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.claude/`, `.agents/`, `.gemini/`, `.mcp.json`, editor tasks, devcontainers | Prompt-injection markers, credential/key file references, hooks, MCP server definitions, instruction skew between `CLAUDE.md`/`AGENTS.md`/`GEMINI.md`, `@` imports, symlinks, hidden HTML comments. |
| `S3` Hidden Unicode | All scanned text files and filenames | Bidirectional override/isolate controls (`U+202E` etc.), Unicode tag characters, zero-width stealth characters. |
| `S4` CI workflows | `.github/workflows`, `.gitea/workflows`, `.forgejo/workflows`, composite `action.yml` | `pull_request_target` checking out PR head code, untrusted `${{ ... }}` input inside `run:` steps, unpinned third-party actions, overly broad `permissions:`. |
| `S5` Dependencies | Lockfiles (`package-lock.json`, `Cargo.lock`, `poetry.lock`, etc.) | Known vulnerabilities via OSV (`osv.dev`) plus OpenSSF Scorecard on GitHub scans. |
| `S6` Build-time code | `package.json` lifecycle scripts (`postinstall`/`preinstall`), `setup.py`, `build.rs`, `Makefile`, `.envrc` | Code that executes automatically on install, build, or entering the directory. |
| `S7` Omarchy plugin | Runs when an Omarchy plugin `manifest.json` (`schemaVersion` + `entryPoints`/`kinds`) exists (`not-applicable` otherwise) | `Text`/`Label` items missing `textFormat: Text.PlainText`, `StdioCollector` uncapped output, shell command strings, `sudo`/`pkexec` invocations, runtime installs, `XMLHttpRequest`, agent instruction files shipped inside a plugin. |

## Check statuses

- `ran`: covered everything the check inspects.
- `partial`: hit a file-size cap, file-count cap, or API limit (inspect full report).
- `skipped`: could not run (never report as clean or passed).
- `not-applicable`: check does not apply (for example `S1` on `--dir` or `S7` on a non-plugin repo).

## Security boundaries (known limits G1 to G8)

- Only the output allowlist is enforced by `scout` code. An agent can still violate safety if it manually reads untrusted files with `read`/`bash`/`WebFetch`.
- Agent mode intentionally omits filenames and line text so hostile strings cannot enter context. The user reads exact locations in a separate terminal.
- A clean report with zero findings is not proof that a repository is safe.
