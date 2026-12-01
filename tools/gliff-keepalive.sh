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
# This does the click.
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
    [[ " $active " == *" $ws "* ]] || continue
    n=$(ssh -o BatchMode=yes -o ConnectTimeout=4 "$SSH_USER@$ip" 'pgrep -c gliff-server' 2>/dev/null | tail -1)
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
