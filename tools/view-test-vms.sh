#!/usr/bin/env bash
#
# Open a viewer window for each test VM.
#
#   tools/view-test-vms.sh          # every VM that has a libvirt domain, over gliff
#   tools/view-test-vms.sh 1 3      # just test1 and test3
#   tools/view-test-vms.sh --vnc 1  # the QEMU console instead, see below
#
# gliff is the default. It mirrors the VM's Hyprland session over ssh, one
# window per VM, so several VMs can be watched side by side. The client runs
# with its own XDG_CONFIG_HOME, so the machine list in the operator's personal
# ~/.config/gliff/config.toml is never read or written. gliff sets no GTK
# application id, so each invocation is its own process and never joins a
# gliff window that is already open.
#
# --no-clipboard is deliberate: without it every connected gliff session can
# read what is copied on the workstation, and the agent under test controls
# the VM.
#
# gliff needs a running Hyprland session and sshd on the VM. It cannot show a
# boot, a crashed session or a machine with no network. For those use --vnc,
# which opens the QEMU console. The VNC servers listen on 127.0.0.1 only. The
# .vv files carry the VNC password so remote-viewer does not prompt, and they
# are chmod 600 for that reason. Regenerate them with tools/make-test-vm.sh if
# the password changes.

set -euo pipefail
CONF_DIR="$HOME/.local/share/opinionated-omarchy"
GLIFF_XDG="$CONF_DIR/gliff-xdg"
SSH_USER="techluddite"

MODE=gliff
if [[ ${1:-} == "--vnc" ]]; then
  MODE=vnc
  shift
fi

VMS=("$@")
if (( ${#VMS[@]} == 0 )); then
  mapfile -t VMS < <(sudo virsh list --all --name | sed -n 's/^opinionated-omarchy-test\([0-9]\+\)$/\1/p' | sort -n)
fi
(( ${#VMS[@]} )) || { echo "no opinionated-omarchy-test domains defined" >&2; exit 1; }

# Looked up by MAC address, because the lease table's hostname column is empty
# for a VM whose lease predates its hostname, and wrong for a fresh clone.
# A VM that runs on another host has no lease here. Its address comes from
# ~/.local/share/opinionated-omarchy/remote-vms, one "<number> <address>" per line.
vm_ip() {
  local mac remote="$HOME/.local/share/opinionated-omarchy/remote-vms"
  if [[ -f $remote ]] && grep -q "^$1 " "$remote"; then
    awk -v n="$1" '$1 == n { print $2 }' "$remote"
    return
  fi
  mac=$(sudo virsh domiflist "opinionated-omarchy-test$1" | awk '$2 == "network" { print $5 }')
  sudo virsh net-dhcp-leases default | awk -v m="$mac" '$3 == m { sub(/\/.*/, "", $5); ip = $5 } END { print ip }'
}

for N in "${VMS[@]}"; do
  dom="opinionated-omarchy-test$N"
  # Never start the local copy of a VM that runs on another host.
  remote_vm=0
  grep -qs "^$N " "$CONF_DIR/remote-vms" && remote_vm=1
  if (( ! remote_vm )) && ! sudo virsh domstate "$dom" 2>/dev/null | grep -q running; then
    echo "$dom is not running; starting it" >&2
    sudo virsh start "$dom" >/dev/null
  fi

  if [[ $MODE == vnc ]]; then
    vv="$CONF_DIR/test$N.vv"
    [[ -f $vv ]] || { echo "no connection file at $vv" >&2; exit 1; }
    remote-viewer "$vv" >/dev/null 2>&1 &
    echo "opened VNC viewer for $dom"
    continue
  fi

  # Wait for a lease and for sshd. A VM that was just started has neither yet.
  ip=""
  for _ in $(seq 1 40); do
    ip=$(vm_ip "$N")
    [[ -n $ip ]] && ssh -o ConnectTimeout=3 -o BatchMode=yes "$SSH_USER@$ip" true 2>/dev/null && break
    ip=""
    sleep 3
  done
  [[ -n $ip ]] || { echo "$dom: no ssh after 120 s; try --vnc $N" >&2; exit 1; }

  # One config directory per VM. gliff reopens a tab for every machine its
  # config lists as open, so clients sharing a directory each connect to all of
  # the VMs opened before them.
  mkdir -p "$GLIFF_XDG/test$N"
  rm -f "$GLIFF_XDG/test$N/gliff/config.toml"
  XDG_CONFIG_HOME="$GLIFF_XDG/test$N" gliff --no-clipboard "$SSH_USER@$ip" >/dev/null 2>&1 &
  echo "opened gliff for $dom at $ip"
done
wait
