#!/bin/bash
# v36 из v35: state-слой — overlayfs для /etc,/usr,/var,/home,/opt,
# path-юнит после разблокировки Сейфа; снимки anos-state snapshot.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v36 plain root from v35"
cp -c "$OUT/v35-root.ext4" "$OUT/v36-plain-root.ext4"
truncate -s $PLAIN "$OUT/v36-plain-root.ext4"

cat > "$OUT/v36-debugfs.cmds" <<EOF
write $PWD/image/anos-state.py /opt/anos/bin/anos-state.py
set_inode_field /opt/anos/bin/anos-state.py mode 0100755
write $PWD/image/anos-state.service /etc/systemd/system/anos-state.service
set_inode_field /etc/systemd/system/anos-state.service mode 0100644
write $PWD/image/anos-state.path /etc/systemd/system/anos-state.path
set_inode_field /etc/systemd/system/anos-state.path mode 0100644
symlink /etc/systemd/system/multi-user.target.wants/anos-state.path ../anos-state.path
symlink /usr/local/bin/anos-state /opt/anos/bin/anos-state.py
rm /opt/anos/agent/opencode/opencode.json
write $PWD/agent/opencode/opencode.json /opt/anos/agent/opencode/opencode.json
set_inode_field /opt/anos/agent/opencode/opencode.json mode 0100644
EOF
"$DBG" -w -f "$OUT/v36-debugfs.cmds" "$OUT/v36-plain-root.ext4" 2>&1 | tail -3

echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-state.py" "$OUT/v36-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-state" "$OUT/v36-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "stat /etc/systemd/system/anos-state.service" "$OUT/v36-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "stat /etc/systemd/system/anos-state.path" "$OUT/v36-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "stat /etc/systemd/system/multi-user.target.wants/anos-state.path" "$OUT/v36-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "cat /etc/systemd/system/multi-user.target.wants/anos-state.path" "$OUT/v36-plain-root.ext4" 2>/dev/null | head -2
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v36-plain-root.ext4" 2>/dev/null | grep -c 'anos-state' | sed 's/^/anos-state mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v36-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v36-plain-root.ext4" "$OUT/v36-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v36-tree.bin" >> "$OUT/v36-plain-root.ext4"; mv "$OUT/v36-plain-root.ext4" "$OUT/v36-root.ext4"
PAY=$(shasum -a 256 "$OUT/v36-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v35/initrd.img" -o "$OUT/v36-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v36-initrd.cpio" "$OUT/v36-initrd2.cpio"
zstd -19 -q -f "$OUT/v36-initrd2.cpio" -o "$OUT/v36-initrd.img"
rm -f "$OUT/v36-initrd.cpio" "$OUT/v36-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v36"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v35/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v36-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v36-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v35/root.ext4" "$OUT/v36-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 36 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
