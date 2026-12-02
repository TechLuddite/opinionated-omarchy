#!/usr/bin/env bash
#
# Create a test VM as a clone of another VM's golden image.
#
#   tools/clone-test-vm.sh 1 3      # new test3 from golden-test1.qcow2
#
# This is the fast path to a third or fourth VM. tools/make-test-vm.sh installs
# from the ISO and then needs an update and a provision, which is most of an
# hour. A clone is a btrfs reflink of an image that is already updated and
# provisioned, so it takes seconds and charges no space until it is written.
# It also means every clone starts from the same bytes, which matters when the
# VMs are compared against each other.
#
# The clone gets its own domain name, UUID, MAC address, NVRAM file and VNC
# port (5900 + number). Once it is up, the script gives it its own hostname and
# ssh host keys, then reboots it.
#
# The machine id is NOT changed, on purpose. Omarchy's boot entries in
# /boot/limine.conf are keyed by machine id. A clone with a new id keeps the
# source's entry as the default, and the first kernel update then writes new
# kernel images under the same paths while that stale entry still carries the
# old image's hash. Limine stops at "hash does not match, press Y", and with
# `quiet: yes` the prompt is invisible, so the VM looks hung at the firmware.
# Two VMs were lost to this on 2026-11-30 before the cause was found.
#
# Until the rename the clone answers to the source's hostname, so it is found by
# MAC address, never by name.
#
# The source VM does not need to be shut off: the golden image is read, not the
# live disk. The source's NVRAM file is copied as it stands.

set -euo pipefail

SRC=${1:?usage: clone-test-vm.sh <source-number> <new-number>}
NEW=${2:?usage: clone-test-vm.sh <source-number> <new-number>}
POOL=/var/lib/libvirt/images
NVRAM=/var/lib/libvirt/qemu/nvram
SSH_USER=techluddite

src_vm="opinionated-omarchy-test$SRC"
new_vm="opinionated-omarchy-test$NEW"
gold="$POOL/golden-test$SRC.qcow2"
disk="$POOL/$new_vm.qcow2"

sudo test -f "$gold" || { echo "no golden image at $gold" >&2; exit 1; }
if sudo virsh dominfo "$new_vm" >/dev/null 2>&1; then
  echo "$new_vm already exists; undefine it first if you mean to replace it" >&2
  exit 1
fi
sudo test ! -e "$disk" || { echo "$disk already exists" >&2; exit 1; }

mac=$(printf '52:54:00:%02x:%02x:%02x' $((RANDOM % 256)) $((RANDOM % 256)) $((RANDOM % 256)))
xml=$(mktemp)
trap 'rm -f "$xml"' EXIT

# --security-info keeps the VNC password, which a plain dumpxml leaves out.
sudo virsh dumpxml --inactive --security-info "$src_vm" \
  | sed -e "s|<name>$src_vm</name>|<name>$new_vm</name>|" \
        -e '/<uuid>/d' \
        -e "s|$POOL/$src_vm.qcow2|$disk|" \
        -e "s|$NVRAM/${src_vm}_VARS.fd|$NVRAM/${new_vm}_VARS.fd|" \
        -e "s|<mac address='[^']*'/>|<mac address='$mac'/>|" \
        -e "s|port='$((5900 + SRC))'|port='$((5900 + NEW))'|" \
  > "$xml"
grep -q "<name>$new_vm</name>" "$xml" && grep -q "$disk" "$xml" && grep -q "$mac" "$xml" \
  || { echo "the domain XML did not rewrite as expected; nothing was created" >&2; exit 1; }

sudo cp --reflink=always "$gold" "$disk"
sudo chown --reference="$POOL/$src_vm.qcow2" "$disk" 2>/dev/null || true
sudo cp "$NVRAM/${src_vm}_VARS.fd" "$NVRAM/${new_vm}_VARS.fd"
sudo chown --reference="$NVRAM/${src_vm}_VARS.fd" "$NVRAM/${new_vm}_VARS.fd"
sudo virsh define "$xml" >/dev/null
sudo virsh start "$new_vm" >/dev/null
echo "$new_vm defined and started, MAC $mac, VNC 127.0.0.1:$((5900 + NEW))"

ip=""
for _ in $(seq 1 60); do
  ip=$(sudo virsh net-dhcp-leases default | awk -v m="$mac" '$3 == m { sub(/\/.*/, "", $5); print $5 }' | tail -1)
  [[ -n $ip ]] && ssh -o ConnectTimeout=3 -o BatchMode=yes -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "$SSH_USER@$ip" true 2>/dev/null && break
  ip=""
  sleep 3
done
[[ -n $ip ]] || { echo "$new_vm: no ssh after 180 s; look at it with tools/view-test-vms.sh --vnc $NEW" >&2; exit 1; }

# The host keys are about to change, so this one connection does not record them.
ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "$SSH_USER@$ip" "
  set -e
  sudo hostnamectl set-hostname $new_vm
  sudo sed -i 's/$src_vm/$new_vm/g' /etc/hosts
  sudo rm -f /etc/ssh/ssh_host_*_key /etc/ssh/ssh_host_*_key.pub
  sudo ssh-keygen -A >/dev/null
  sudo systemctl reboot
" || true
echo "$new_vm renamed and rebooting. Find its address with:"
echo "  sudo virsh net-dhcp-leases default | grep $mac"
