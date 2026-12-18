#!/bin/bash
# v35 из v34: root-оператор (Unix-брокер + CLI anos-root) и обновлённый
# системный промпт со ссылкой на anos-root.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v35 plain root from v34"
cp -c "$OUT/v34-root.ext4" "$OUT/v35-plain-root.ext4"
truncate -s $PLAIN "$OUT/v35-plain-root.ext4"

cat > "$OUT/v35-debugfs.cmds" <<EOF
write $PWD/image/anos-root-broker.py /opt/anos/bin/anos-root-broker.py
set_inode_field /opt/anos/bin/anos-root-broker.py mode 0100755
write $PWD/image/anos-root /usr/local/bin/anos-root
set_inode_field /usr/local/bin/anos-root mode 0100755
write $PWD/image/anos-root-operator.service /etc/systemd/system/anos-root-operator.service
set_inode_field /etc/systemd/system/anos-root-operator.service mode 0100644
symlink /etc/systemd/system/multi-user.target.wants/anos-root-operator.service ../anos-root-operator.service
rm /opt/anos/agent/opencode/opencode.json
write $PWD/agent/opencode/opencode.json /opt/anos/agent/opencode/opencode.json
set_inode_field /opt/anos/agent/opencode/opencode.json mode 0100644
EOF
"$DBG" -w -f "$OUT/v35-debugfs.cmds" "$OUT/v35-plain-root.ext4" 2>&1 | tail -3

echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-root-broker.py" "$OUT/v35-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-root" "$OUT/v35-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /etc/systemd/system/anos-root-operator.service" "$OUT/v35-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "stat /etc/systemd/system/multi-user.target.wants/anos-root-operator.service" "$OUT/v35-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "cat /etc/systemd/system/multi-user.target.wants/anos-root-operator.service" "$OUT/v35-plain-root.ext4" 2>/dev/null | head -2
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v35-plain-root.ext4" 2>/dev/null | grep -c 'anos-root' | sed 's/^/anos-root mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v35-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v35-plain-root.ext4" "$OUT/v35-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v35-tree.bin" >> "$OUT/v35-plain-root.ext4"; mv "$OUT/v35-plain-root.ext4" "$OUT/v35-root.ext4"
PAY=$(shasum -a 256 "$OUT/v35-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v34/initrd.img" -o "$OUT/v35-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v35-initrd.cpio" "$OUT/v35-initrd2.cpio"
zstd -19 -q -f "$OUT/v35-initrd2.cpio" -o "$OUT/v35-initrd.img"
rm -f "$OUT/v35-initrd.cpio" "$OUT/v35-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v35"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v34/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v35-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v35-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v34/root.ext4" "$OUT/v35-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 35 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
