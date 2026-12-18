#!/bin/bash
# v33: из восстановленного v32 root.ext4 исправить режим opencode.json (0600 -> 0644),
# пересчитать verity/initrd, собрать и подписать пакет (дельта от v32).
set -euo pipefail
cd "$(dirname "$0")/.."
REC="$PWD/recovery/v32"
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== verify v32 root sha"
[ "$(shasum -a 256 "$REC/root.ext4" | awk '{print $1}')" = "d08302ee5c86b246eabbe6b51fd4228f01a263a819c65431014dac251b6f0990" ]
[ "$(stat -f%z "$REC/root.ext4")" = 3050283008 ]

echo "== make v33 plain root (clone + truncate)"
cp -c "$REC/root.ext4" "$OUT/v33-plain-root.ext4"
truncate -s $PLAIN "$OUT/v33-plain-root.ext4"
"$DBG" -w -R "set_inode_field /opt/anos/agent/opencode/opencode.json mode 0100644" "$OUT/v33-plain-root.ext4"
"$DBG" -R "stat /opt/anos/agent/opencode/opencode.json" "$OUT/v33-plain-root.ext4" 2>/dev/null | grep -E "Mode|Size"
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v33-plain-root.ext4" 2>&1 | tail -1

echo "== verity tree"
T=$(python3 -B lab/verity-tree-native.py "$OUT/v33-plain-root.ext4" "$OUT/v33-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p')
RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v33-tree.bin" >> "$OUT/v33-plain-root.ext4"
mv "$OUT/v33-plain-root.ext4" "$OUT/v33-root.ext4"
PAY=$(shasum -a 256 "$OUT/v33-root.ext4" | awk '{print $1}')
echo "PAY=$PAY DB=$DB RH=$RH"

echo "== initrd descriptor"
zstd -d -q -f "$REC/initrd.img" -o "$OUT/v33-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v33-initrd.cpio" "$OUT/v33-initrd2.cpio"
zstd -19 -q -f "$OUT/v33-initrd2.cpio" -o "$OUT/v33-initrd.img"
rm -f "$OUT/v33-initrd.cpio" "$OUT/v33-initrd2.cpio"

echo "== package v33"
PKG="$OUT/anos-acer-ab-v33"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$REC/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v33-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v33-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$REC/root.ext4" "$OUT/v33-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 33 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
