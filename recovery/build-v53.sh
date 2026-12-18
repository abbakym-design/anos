#!/bin/bash
# v53 из v52: «чистый» образ — удалены lab-SSH unit, ключи /etc/anos-ssh и want-ссылка.
# ssh.service/ssh.socket остаются замаскированы на /dev/null; CDP в образ не входит.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v53 plain root from v52"
cp -c "$OUT/v52-root.ext4" "$OUT/v53-plain-root.ext4"
truncate -s $PLAIN "$OUT/v53-plain-root.ext4"

cat > "$OUT/v53-debugfs.cmds" <<EOF
rm /etc/systemd/system/multi-user.target.wants/anos-lab-sshd.service
rm /etc/systemd/system/anos-lab-sshd.service
rm /etc/anos-ssh/authorized_keys
rm /etc/anos-ssh/host_ed25519
rm /etc/anos-ssh/sshd_config
rmdir /etc/anos-ssh
EOF
"$DBG" -w -f "$OUT/v53-debugfs.cmds" "$OUT/v53-plain-root.ext4" 2>&1 | tail -3

echo "== clean checks"
"$DBG" -R "ls /etc/systemd/system/multi-user.target.wants" "$OUT/v53-plain-root.ext4" 2>/dev/null | grep -c anos-lab-sshd || true
"$DBG" -R "ls /etc/systemd/system" "$OUT/v53-plain-root.ext4" 2>/dev/null | grep -c anos-lab-sshd || true
"$DBG" -R "ls /etc" "$OUT/v53-plain-root.ext4" 2>/dev/null | grep -c anos-ssh || true
"$DBG" -R "ls -l /etc/systemd/system/ssh.service" "$OUT/v53-plain-root.ext4" 2>/dev/null | tail -1
echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-state.py" "$OUT/v53-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-state" "$OUT/v53-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "stat /etc/systemd/system/anos-state.service" "$OUT/v53-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v53-plain-root.ext4" 2>/dev/null | grep -c 'anos-state' | sed 's/^/anos-state mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v53-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v53-plain-root.ext4" "$OUT/v53-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v53-tree.bin" >> "$OUT/v53-plain-root.ext4"; mv "$OUT/v53-plain-root.ext4" "$OUT/v53-root.ext4"
PAY=$(shasum -a 256 "$OUT/v53-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v52/initrd.img" -o "$OUT/v53-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v53-initrd.cpio" "$OUT/v53-initrd2.cpio"
zstd -19 -q -f "$OUT/v53-initrd2.cpio" -o "$OUT/v53-initrd.img"
rm -f "$OUT/v53-initrd.cpio" "$OUT/v53-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v53"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v52/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v53-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v53-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v35/root.ext4" "$OUT/v53-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 53 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
