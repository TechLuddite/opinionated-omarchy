#!/usr/bin/env bash
#
# Put the test VMs into the standard look for typed runs.
#
#   tools/standard-desktop.sh          # every VM that has a theme below
#   tools/standard-desktop.sh 2        # just test2
#
# The standard, set by the operator on 2026-11-30: each VM looks like a stock
# Omarchy desktop, with the bar on, nothing tiled across the screen, and its own
# theme so four windows can be told apart at a glance.
#
#   test1  Tokyo Night    pi, no skill
#   test2  Solitude       pi, with the skill
#   test3  Gruvbox        opencode, no skill
#   test4  Nord           opencode, with the skill
#
# The arms are in skillbench/compose.yaml (SB_VMS), not here. The themes are here
# because they are how a person watching knows which arm is which.
#
# Three things on a provisioned VM are not stock, and this undoes them:
#   - bench-mirror.service, the read-only tmux terminal provision-bench-vm.sh
#     starts. It fills the screen. The typed lane opens its own terminal, so the
#     mirror is disabled. bench-tmux.service stays, because headless runs use it.
#   - the bar, which earlier bench cases left switched off in the golden images.
#   - a leftover custom theme from the same cases.
#
# Run it with the VMs up and logged in. It changes only user-level state, so
# save a golden image afterwards if the look should survive a reset.

set -euo pipefail
SSH_USER=techluddite
# The picture area of one gliff window in the two by two grid on a 2560x1440 monitor.
# Set live only: the bench sets it again at the start of every case.
MODE=${SB_VM_MODE:-1260x640@60}
declare -A THEME=( [1]="Tokyo Night" [2]="Solitude" [3]="Gruvbox" [4]="Nord" )

VMS=("$@")
(( ${#VMS[@]} )) || VMS=(1 2 3 4)

vm_ip() {
  local mac
  mac=$(sudo virsh domiflist "opinionated-omarchy-test$1" | awk '$2 == "network" { print $5 }')
  sudo virsh net-dhcp-leases default | awk -v m="$mac" '$3 == m { sub(/\/.*/, "", $5); ip = $5 } END { print ip }'
}

for N in "${VMS[@]}"; do
  theme=${THEME[$N]:-}
  [[ -n $theme ]] || { echo "test$N has no theme in the standard; add one above" >&2; exit 1; }
  ip=$(vm_ip "$N")
  [[ -n $ip ]] || { echo "test$N has no DHCP lease; is it running?" >&2; exit 1; }
  # A login shell, because omarchy-* needs OMARCHY_PATH and plain ssh does not set it.
  ssh -o BatchMode=yes "$SSH_USER@$ip" "bash -lc '
    export XDG_RUNTIME_DIR=/run/user/\$(id -u) WAYLAND_DISPLAY=wayland-1
    export DBUS_SESSION_BUS_ADDRESS=unix:path=\$XDG_RUNTIME_DIR/bus
    export HYPRLAND_INSTANCE_SIGNATURE=\$(ls -t \$XDG_RUNTIME_DIR/hypr | head -1)
    systemctl --user disable --now bench-mirror.service >/dev/null 2>&1 || true
    [[ -e ~/.local/state/omarchy/toggles/bar-off ]] && omarchy-toggle-bar >/dev/null 2>&1
    # The mode goes first and the theme second, with a pause between. A mode change
    # made while omarchy-theme-set was still switching hung Hyprland on test2 on
    # 2026-11-30: hyprctl stopped answering and the VM needed a reboot.
    timeout 15 hyprctl eval \"hl.monitor({ output = \\\"\\\", mode = \\\"$MODE\\\", position = \\\"auto\\\", scale = 1 })\" >/dev/null 2>&1
    sleep 2
    # Only when it differs: setting the theme that is already active advances to its
    # next wallpaper, and the wallpaper is part of the look.
    want=\$(echo \"$theme\" | tr \"A-Z \" \"a-z-\")
    [[ \$(cat ~/.local/state/omarchy/current/theme.name) == \"\$want\" ]] || omarchy-theme-set \"$theme\" >/dev/null 2>&1
    sleep 3
    echo \"\$(hostname): mode \$(hyprctl -j monitors | jq -r \".[0]|\\\"\\(.width)x\\(.height)\\\"\"), theme \$(cat ~/.local/state/omarchy/current/theme.name), bar \$([[ -e ~/.local/state/omarchy/toggles/bar-off ]] && echo off || echo on), mirror \$(systemctl --user is-enabled bench-mirror.service 2>/dev/null || true)\"
  '"
done
