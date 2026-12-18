#!/bin/bash
# v34 из v33: очистить /etc/opencode/opencode.json (policies -> []) — глобальные
# политики OpenCode блокировали shell; обновить permissions (allow) в конфиге агента.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v34 plain root from v33"
cp -c "$OUT/v33-root.ext4" "$OUT/v34-plain-root.ext4"
truncate -s $PLAIN "$OUT/v34-plain-root.ext4"
printf '{"policies": []}\n' > "$OUT/v34-empty-policies.json"
"$DBG" -w -R "rm /etc/opencode/opencode.json" "$OUT/v34-plain-root.ext4"
"$DBG" -w -R "write $OUT/v34-empty-policies.json /etc/opencode/opencode.json" "$OUT/v34-plain-root.ext4"
"$DBG" -w -R "set_inode_field /etc/opencode/opencode.json mode 0100644" "$OUT/v34-plain-root.ext4"
"$DBG" -w -R "rm /opt/anos/agent/opencode/opencode.json" "$OUT/v34-plain-root.ext4"
"$DBG" -w -R "write $PWD/agent/opencode/opencode.json /opt/anos/agent/opencode/opencode.json" "$OUT/v34-plain-root.ext4"
"$DBG" -w -R "set_inode_field /opt/anos/agent/opencode/opencode.json mode 0100644" "$OUT/v34-plain-root.ext4"
"$DBG" -R "cat /etc/opencode/opencode.json" "$OUT/v34-plain-root.ext4" 2>/dev/null | tail -1
"$DBG" -R "stat /opt/anos/agent/opencode/opencode.json" "$OUT/v34-plain-root.ext4" 2>/dev/null | grep -E "Mode|Size"
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v34-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v34-plain-root.ext4" "$OUT/v34-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v34-tree.bin" >> "$OUT/v34-plain-root.ext4"; mv "$OUT/v34-plain-root.ext4" "$OUT/v34-root.ext4"
PAY=$(shasum -a 256 "$OUT/v34-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v33/initrd.img" -o "$OUT/v34-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v34-initrd.cpio" "$OUT/v34-initrd2.cpio"
zstd -19 -q -f "$OUT/v34-initrd2.cpio" -o "$OUT/v34-initrd.img"
rm -f "$OUT/v34-initrd.cpio" "$OUT/v34-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v34"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v33/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v34-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v34-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v33/root.ext4" "$OUT/v34-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 34 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
