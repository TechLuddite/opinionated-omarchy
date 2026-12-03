#!/usr/bin/env bash
#
# Keep the test VMs' gliff windows connected.
#
#   tools/gliff-keepalive.sh            # loop forever, checking every 20 s
#   tools/gliff-keepalive.sh --once     # one pass
#
# A gliff window does not reconnect by itself. When its VM reboots, which the
# bench does to recover a frozen compositor and which every update does, the
# window shows "Disconnected: click the tab to reconnect" until someone does.
# This does the click. It also keeps each VM awake: it switches the shell's idle
# timer off and types the password into a VM that has locked.
#
# It acts only on a window whose VM answers ssh and has NO gliff-server
# running, so a healthy session is never touched and a VM that is still
# booting is left alone until it is up. It clicks only while the window's
# workspace is the one showing, because a click needs the window on screen.
# The pointer is moved to the tab, clicked, and put back where it was.
#
# It is installed as a user service by the unit beside it:
#   systemctl --user enable --now opinionated-omarchy-gliff-keepalive.service

set -uo pipefail
SSH_USER=techluddite

pass() {
  local clients active
  clients=$(hyprctl -j clients 2>/dev/null) || return 0
  active=$(hyprctl -j monitors 2>/dev/null | jq -r '.[].activeWorkspace.id' | tr '\n' ' ')
  jq -r '.[] | select(.class == "gliff") | "\(.title) \(.at[0]) \(.at[1]) \(.workspace.id)"' <<<"$clients" |
  while read -r title _ _ x y ws; do
    ip=${title#"$SSH_USER@"}
    [[ $ip =~ ^[0-9.]+$ ]] || continue
    # A VM that has locked, or whose shell has idle switched back on, is put right
    # here. This needs no click, so it does not wait for the workspace to be showing.
    # The password is the test VMs' published one. See "Credentials" in CLAUDE.md.
    timeout 30 ssh -n -o BatchMode=yes -o ConnectTimeout=4 "$SSH_USER@$ip" 'bash -lc "
      export XDG_RUNTIME_DIR=/run/user/\$(id -u) WAYLAND_DISPLAY=wayland-1
      export HYPRLAND_INSTANCE_SIGNATURE=\$(ls -t \$XDG_RUNTIME_DIR/hypr | head -1)
      timeout 8 omarchy-shell -q idle disable >/dev/null 2>&1
      if timeout 8 omarchy-hyprland-session-locked; then
        wtype -k Return; sleep 1; wtype -d 40 omarchytest; sleep 0.3; wtype -k Return; echo unlocked
      fi"' 2>/dev/null | grep -q unlocked && echo "$(date +%H:%M:%S) unlocked $ip"
    [[ " $active " == *" $ws "* ]] || continue
    n=$(timeout 15 ssh -n -o BatchMode=yes -o ConnectTimeout=4 "$SSH_USER@$ip" 'pgrep -c gliff-server' 2>/dev/null | tail -1)
    [[ $n == 0 ]] || continue                 # empty means ssh failed: the VM is not up yet
    pos=$(hyprctl -j cursorpos | jq -r '"\(.x) \(.y)"')
    hyprctl dispatch "hl.dsp.cursor.move({ x = $((x + 78)), y = $((y + 22)) })" >/dev/null
    sleep 0.3; ydotool click 0xC0 >/dev/null; sleep 0.5
    hyprctl dispatch "hl.dsp.cursor.move({ x = ${pos% *}, y = ${pos#* } })" >/dev/null
    echo "$(date +%H:%M:%S) reconnected $ip"
  done
}

if [[ ${1:-} == "--once" ]]; then pass; exit 0; fi
while true; do pass; sleep 20; done
