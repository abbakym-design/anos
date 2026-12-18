#!/bin/bash
# v41 из v40: авто-блокировка по бездействию 300с откладывается, пока идёт задача; после неё — 300с.
# (иначе 15-минутный операторский прогон обрывался бы на 5-й минуте блокировкой Сейфа).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v41 plain root from v40"
cp -c "$OUT/v40-root.ext4" "$OUT/v41-plain-root.ext4"
truncate -s $PLAIN "$OUT/v41-plain-root.ext4"

cat > "$OUT/v41-debugfs.cmds" <<EOF
rm /opt/anos/apps/ai-shell/main.cjs
write $PWD/apps/ai-shell/main.cjs /opt/anos/apps/ai-shell/main.cjs
set_inode_field /opt/anos/apps/ai-shell/main.cjs mode 0100644
EOF
"$DBG" -w -f "$OUT/v41-debugfs.cmds" "$OUT/v41-plain-root.ext4" 2>&1 | tail -3

echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-state.py" "$OUT/v41-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-state" "$OUT/v41-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "stat /etc/systemd/system/anos-state.service" "$OUT/v41-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v41-plain-root.ext4" 2>/dev/null | grep -c 'anos-state' | sed 's/^/anos-state mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v41-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v41-plain-root.ext4" "$OUT/v41-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v41-tree.bin" >> "$OUT/v41-plain-root.ext4"; mv "$OUT/v41-plain-root.ext4" "$OUT/v41-root.ext4"
PAY=$(shasum -a 256 "$OUT/v41-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v40/initrd.img" -o "$OUT/v41-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v41-initrd.cpio" "$OUT/v41-initrd2.cpio"
zstd -19 -q -f "$OUT/v41-initrd2.cpio" -o "$OUT/v41-initrd.img"
rm -f "$OUT/v41-initrd.cpio" "$OUT/v41-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v41"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v40/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v41-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v41-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v35/root.ext4" "$OUT/v41-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 41 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
