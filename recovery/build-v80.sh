#!/bin/bash
# v80 = v79 + Intel IMSM RAID0 support: mdadm/mdmon in root and initrd;
# initrd assembles the array before waiting for the carrier UUID;
# installer assembles arrays before listing partitions; v80 adds dedicated ANOS ESP. Manifest 80.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v80 plain root from v79"
cp -c "$OUT/v79-root.ext4" "$OUT/v80-plain-root.ext4"
truncate -s $PLAIN "$OUT/v80-plain-root.ext4"

cat > "$OUT/v80-debugfs.cmds" <<'CMDS'
rm /opt/anos/bin/anos-installer.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-installer.py /opt/anos/bin/anos-installer.py
set_inode_field /opt/anos/bin/anos-installer.py mode 0100755
rm /usr/sbin/mdadm
write /tmp/mdadm-files/usr/sbin/mdadm /usr/sbin/mdadm
set_inode_field /usr/sbin/mdadm mode 0100755
rm /usr/sbin/mdmon
write /tmp/mdadm-files/usr/sbin/mdmon /usr/sbin/mdmon
set_inode_field /usr/sbin/mdmon mode 0100755
rm /usr/sbin/mkfs.vfat
write /tmp/dosfstools-files/usr/sbin/mkfs.vfat /usr/sbin/mkfs.vfat
set_inode_field /usr/sbin/mkfs.vfat mode 0100755
CMDS
for f in 01-md-raid-creating.rules 63-md-raid-arrays.rules 64-md-raid-assembly.rules 69-md-clustered-confirm-device.rules; do
  cat >> "$OUT/v80-debugfs.cmds" <<CMDS
rm /usr/lib/udev/rules.d/$f
write /tmp/mdadm-files/usr/lib/udev/rules.d/$f /usr/lib/udev/rules.d/$f
set_inode_field /usr/lib/udev/rules.d/$f mode 0100644
CMDS
done
"$DBG" -w -f "$OUT/v80-debugfs.cmds" "$OUT/v80-plain-root.ext4" 2>&1 | tail -3
for f in /usr/sbin/mdadm /usr/sbin/mdmon; do "$DBG" -R "stat $f" "$OUT/v80-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'; done
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v80-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v80-plain-root.ext4" "$OUT/v80-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v80-tree.bin" >> "$OUT/v80-plain-root.ext4"; mv "$OUT/v80-plain-root.ext4" "$OUT/v80-root.ext4"
PAY=$(shasum -a 256 "$OUT/v80-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v79/initrd.img" -o "$OUT/v80-initrd.cpio"
python3 -B lab/patch-initrd-mdadm.py "$OUT/v80-initrd.cpio" "$OUT/v80-initrd-mdadm.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v80-initrd-mdadm.cpio" "$OUT/v80-initrd2.cpio"
zstd -19 -q -f "$OUT/v80-initrd2.cpio" -o "$OUT/v80-initrd.img"
rm -f "$OUT/v80-initrd.cpio" "$OUT/v80-initrd-mdadm.cpio" "$OUT/v80-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v80"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v79/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v80-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v80-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v79/root.ext4" "$OUT/v80-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 80 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
