#!/bin/bash
# v42 из v41: lock() не падает, если remount carrier в ro даёт EBUSY (state-слой).
# Пишет предупреждение в journal и продолжает блокировку Сейфа.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v42 plain root from v41"
cp -c "$OUT/v41-root.ext4" "$OUT/v42-plain-root.ext4"
truncate -s $PLAIN "$OUT/v42-plain-root.ext4"

cat > "$OUT/v42-debugfs.cmds" <<EOF
rm /opt/anos/bin/anos-vault
write $PWD/image/anos-vault.py /opt/anos/bin/anos-vault
set_inode_field /opt/anos/bin/anos-vault mode 0100755
EOF
"$DBG" -w -f "$OUT/v42-debugfs.cmds" "$OUT/v42-plain-root.ext4" 2>&1 | tail -3

echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-state.py" "$OUT/v42-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-state" "$OUT/v42-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "stat /etc/systemd/system/anos-state.service" "$OUT/v42-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v42-plain-root.ext4" 2>/dev/null | grep -c 'anos-state' | sed 's/^/anos-state mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v42-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v42-plain-root.ext4" "$OUT/v42-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v42-tree.bin" >> "$OUT/v42-plain-root.ext4"; mv "$OUT/v42-plain-root.ext4" "$OUT/v42-root.ext4"
PAY=$(shasum -a 256 "$OUT/v42-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v41/initrd.img" -o "$OUT/v42-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v42-initrd.cpio" "$OUT/v42-initrd2.cpio"
zstd -19 -q -f "$OUT/v42-initrd2.cpio" -o "$OUT/v42-initrd.img"
rm -f "$OUT/v42-initrd.cpio" "$OUT/v42-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v42"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v41/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v42-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v42-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v35/root.ext4" "$OUT/v42-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 42 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
