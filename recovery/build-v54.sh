#!/bin/bash
# v54 = v53 (clean, без lab SSH) + anos-clean-smoke.service: если через 180 с нет chat-ready — reboot на активный v52.
# Этот слой — только для автономной проверки чистого образа; финальный v55 = v54 без smoke.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v54 plain root from v53"
cp -c "$OUT/v53-root.ext4" "$OUT/v54-plain-root.ext4"
truncate -s $PLAIN "$OUT/v54-plain-root.ext4"

cat > "$OUT/v54-debugfs.cmds" <<EOF
write $PWD/image/anos-clean-smoke.service /etc/systemd/system/anos-clean-smoke.service
set_inode_field /etc/systemd/system/anos-clean-smoke.service mode 0100644
symlink /etc/systemd/system/multi-user.target.wants/anos-clean-smoke.service ../anos-clean-smoke.service
EOF
"$DBG" -w -f "$OUT/v54-debugfs.cmds" "$OUT/v54-plain-root.ext4" 2>&1 | tail -3

echo "== clean checks"
"$DBG" -R "ls /etc/systemd/system/multi-user.target.wants" "$OUT/v54-plain-root.ext4" 2>/dev/null | grep -c anos-lab-sshd || true
"$DBG" -R "ls /etc/systemd/system" "$OUT/v54-plain-root.ext4" 2>/dev/null | grep -c anos-lab-sshd || true
"$DBG" -R "ls /etc" "$OUT/v54-plain-root.ext4" 2>/dev/null | grep -c anos-ssh || true
"$DBG" -R "ls -l /etc/systemd/system/ssh.service" "$OUT/v54-plain-root.ext4" 2>/dev/null | tail -1
echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-state.py" "$OUT/v54-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-state" "$OUT/v54-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "stat /etc/systemd/system/anos-state.service" "$OUT/v54-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v54-plain-root.ext4" 2>/dev/null | grep -c 'anos-state' | sed 's/^/anos-state mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v54-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v54-plain-root.ext4" "$OUT/v54-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v54-tree.bin" >> "$OUT/v54-plain-root.ext4"; mv "$OUT/v54-plain-root.ext4" "$OUT/v54-root.ext4"
PAY=$(shasum -a 256 "$OUT/v54-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v53/initrd.img" -o "$OUT/v54-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v54-initrd.cpio" "$OUT/v54-initrd2.cpio"
zstd -19 -q -f "$OUT/v54-initrd2.cpio" -o "$OUT/v54-initrd.img"
rm -f "$OUT/v54-initrd.cpio" "$OUT/v54-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v54"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v53/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v54-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v54-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v52/root.ext4" "$OUT/v54-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 54 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
