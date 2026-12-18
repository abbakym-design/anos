#!/bin/sh
# Внесение пропатченного vault-gate.js в корень v10 (vdb).
set -eu
work=/var/tmp/v11patch
rm -rf "$work"; mkdir -p "$work/root"
dev=$(losetup --find --show --partscan /dev/vdb)
trap 'umount "$work/root" 2>/dev/null || true; losetup -d "$dev" 2>/dev/null || true' EXIT
mount -o rw,noload "$dev" "$work/root"
install -m 644 /tmp/vault-gate.js "$work/root/opt/anos/apps/ai-shell/vault-gate.js"
cmp "$work/root/opt/anos/apps/ai-shell/vault-gate.js" /tmp/vault-gate.js
grep -c 'setInterval.*status' "$work/root/opt/anos/apps/ai-shell/vault-gate.js"
sync
umount "$work/root"
losetup -d "$dev"
trap - EXIT
echo PATCHED
