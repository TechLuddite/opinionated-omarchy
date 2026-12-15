#!/usr/bin/env bash
# Install or uninstall the unified this-device-and-os skill pack (main skill +
# six task-named tdos routers + tdos CLI symlink in ~/.local/bin/tdos).
#
# Usage:
#   ./install.sh [--uninstall] [--dry-run]
#
# Never touches /usr/share/omarchy/. Only updates user-owned skill directories
# (~/.agents/skills, ~/.pi/agent/skills, ~/.claude/skills, ~/.codex/skills,
# ~/.gemini/config/skills) and ~/.local/bin/tdos.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAIN_SKILL="$SCRIPT_DIR/this-device-and-os"
ROUTERS_DIR="$SCRIPT_DIR/routers"
STOCK_SKILLS="${OMARCHY_STOCK_SKILLS:-/usr/share/omarchy/default/agents/skills}"
BIN_DIR="${HOME}/.local/bin"

ROUTER_NAMES=(
  omarchy-make-game
  omarchy-make-app
  omarchy-make-plugin
  omarchy-make-theme
  omarchy-diagnose-crash
  omarchy-contribute
  luddite-scout
)

TARGET_DIRS=(
  "${HOME}/.agents/skills"
  "${HOME}/.pi/agent/skills"
  "${HOME}/.claude/skills"
  "${HOME}/.codex/skills"
  "${HOME}/.gemini/config/skills"
)

UNINSTALL=0
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --uninstall) UNINSTALL=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      sed -n '2,11p' "$0"
      exit 0
      ;;
    *)
      echo "unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

run() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

if [[ "$UNINSTALL" -eq 1 ]]; then
  for d in "${TARGET_DIRS[@]}"; do
    [[ -d "$d" ]] || continue
    [[ -L "$d/this-device-and-os" ]] && run rm -f "$d/this-device-and-os"
    if [[ -d "$STOCK_SKILLS/omarchy" ]]; then
      run ln -sfn "$STOCK_SKILLS/omarchy" "$d/omarchy"
    fi
    for r in "${ROUTER_NAMES[@]}"; do
      if [[ -d "$d/$r" && ! -L "$d/$r" && -L "$d/$r/SKILL.md" ]]; then
        run rm -rf "$d/$r"
      fi
      if [[ -d "$STOCK_SKILLS/$r" ]]; then
        run ln -sfn "$STOCK_SKILLS/$r" "$d/$r"
      elif [[ -L "$d/$r" ]]; then
        run rm -f "$d/$r"
      fi
    done
  done
  if [[ -L "$BIN_DIR/tdos" ]]; then
    run rm -f "$BIN_DIR/tdos"
  fi
  echo "Restored stock Omarchy skill links and removed tdos symlinks."
  exit 0
fi

if [[ ! -f "$MAIN_SKILL/data/upstream.db" ]]; then
  echo "Building upstream.db first..."
  run python3 "$SCRIPT_DIR/build_upstream.py"
fi

run mkdir -p "$BIN_DIR"
run ln -sfn "$MAIN_SKILL/scripts/tdos" "$BIN_DIR/tdos"

linked_dirs=0
for d in "${TARGET_DIRS[@]}"; do
  # Always create ~/.agents/skills; update other harness dirs if their parent exists.
  parent="$(dirname "$d")"
  if [[ "$d" == "${HOME}/.agents/skills" || -d "$parent" ]]; then
    run mkdir -p "$d"
    # Remove stock omarchy symlink so this-device-and-os is the sole OS skill.
    if [[ -L "$d/omarchy" ]]; then
      run rm -f "$d/omarchy"
    fi
    run ln -sfn "$MAIN_SKILL" "$d/this-device-and-os"
    for r in "${ROUTER_NAMES[@]}"; do
      [[ -L "$d/$r" ]] && run rm -f "$d/$r"
      run mkdir -p "$d/$r"
      run ln -sfn "$ROUTERS_DIR/$r/SKILL.md" "$d/$r/SKILL.md"
    done
    linked_dirs=$((linked_dirs + 1))
  fi
done

if [[ "$DRY_RUN" -eq 0 ]]; then
  "$MAIN_SKILL/scripts/tdos" register-pack >/dev/null 2>&1 || true
fi

echo "Installed this-device-and-os + ${#ROUTER_NAMES[@]} tdos routers into $linked_dirs harness dir(s) and $BIN_DIR/tdos."
