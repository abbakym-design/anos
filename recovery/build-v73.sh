#!/bin/bash
# v73 = v70 + Disk tools (parted 3.6, ntfsresize/ntfs-3g 2022.10.3, dmidecode,
#        libparted2t64/libntfs/libfuse3) and guided shrink-NTFS flow in the
#        installer.  Manifest version 73.
# v70 = v68 + clear one-shot via bootctl set-oneshot ""; manifest 70.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v73 plain root from v70"
cp -c "$OUT/v70-root.ext4" "$OUT/v73-plain-root.ext4"
truncate -s $PLAIN "$OUT/v73-plain-root.ext4"

cat > "$OUT/v73-debugfs.cmds" <<EOF
rm /opt/anos/bin/anos-installer.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-installer.py /opt/anos/bin/anos-installer.py
set_inode_field /opt/anos/bin/anos-installer.py mode 0100755
rm /usr/sbin/parted
write /tmp/disk-tools/usr/sbin/parted /usr/sbin/parted
set_inode_field /usr/sbin/parted mode 0100755
rm /usr/sbin/partprobe
write /tmp/disk-tools/usr/sbin/partprobe /usr/sbin/partprobe
set_inode_field /usr/sbin/partprobe mode 0100755
rm /usr/sbin/ntfsresize
write /tmp/disk-tools/usr/sbin/ntfsresize /usr/sbin/ntfsresize
set_inode_field /usr/sbin/ntfsresize mode 0100755
rm /usr/bin/ntfsfix
write /tmp/disk-tools/usr/bin/ntfsfix /usr/bin/ntfsfix
set_inode_field /usr/bin/ntfsfix mode 0100755
rm /usr/sbin/dmidecode
write /tmp/disk-tools/usr/sbin/dmidecode /usr/sbin/dmidecode
set_inode_field /usr/sbin/dmidecode mode 0100755
rm /usr/lib/x86_64-linux-gnu/libparted.so.2.0.5
write /tmp/disk-tools/usr/lib/x86_64-linux-gnu/libparted.so.2.0.5 /usr/lib/x86_64-linux-gnu/libparted.so.2.0.5
set_inode_field /usr/lib/x86_64-linux-gnu/libparted.so.2.0.5 mode 0100644
rm /usr/lib/x86_64-linux-gnu/libntfs-3g.so.89.0.0
write /tmp/disk-tools/usr/lib/x86_64-linux-gnu/libntfs-3g.so.89.0.0 /usr/lib/x86_64-linux-gnu/libntfs-3g.so.89.0.0
set_inode_field /usr/lib/x86_64-linux-gnu/libntfs-3g.so.89.0.0 mode 0100644
rm /usr/lib/x86_64-linux-gnu/libfuse3.so.3.17.2
write /tmp/disk-tools/usr/lib/x86_64-linux-gnu/libfuse3.so.3.17.2 /usr/lib/x86_64-linux-gnu/libfuse3.so.3.17.2
set_inode_field /usr/lib/x86_64-linux-gnu/libfuse3.so.3.17.2 mode 0100644
rm /usr/lib/x86_64-linux-gnu/libparted.so.2
write /tmp/disk-tools/usr/lib/x86_64-linux-gnu/libparted.so.2.0.5 /usr/lib/x86_64-linux-gnu/libparted.so.2
set_inode_field /usr/lib/x86_64-linux-gnu/libparted.so.2 mode 0100644
rm /usr/lib/x86_64-linux-gnu/libntfs-3g.so.89
write /tmp/disk-tools/usr/lib/x86_64-linux-gnu/libntfs-3g.so.89.0.0 /usr/lib/x86_64-linux-gnu/libntfs-3g.so.89
set_inode_field /usr/lib/x86_64-linux-gnu/libntfs-3g.so.89 mode 0100644
rm /usr/lib/x86_64-linux-gnu/libfuse3.so.4
write /tmp/disk-tools/usr/lib/x86_64-linux-gnu/libfuse3.so.3.17.2 /usr/lib/x86_64-linux-gnu/libfuse3.so.4
set_inode_field /usr/lib/x86_64-linux-gnu/libfuse3.so.4 mode 0100644
EOF
"$DBG" -w -f "$OUT/v73-debugfs.cmds" "$OUT/v73-plain-root.ext4" 2>&1 | tail -3

"$DBG" -R "stat /usr/sbin/parted" "$OUT/v73-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "stat /usr/sbin/ntfsresize" "$OUT/v73-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v73-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v73-plain-root.ext4" "$OUT/v73-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v73-tree.bin" >> "$OUT/v73-plain-root.ext4"; mv "$OUT/v73-plain-root.ext4" "$OUT/v73-root.ext4"
PAY=$(shasum -a 256 "$OUT/v73-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v70/initrd.img" -o "$OUT/v73-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v73-initrd.cpio" "$OUT/v73-initrd2.cpio"
zstd -19 -q -f "$OUT/v73-initrd2.cpio" -o "$OUT/v73-initrd.img"
rm -f "$OUT/v73-initrd.cpio" "$OUT/v73-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v73"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v70/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v73-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v73-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v70/root.ext4" "$OUT/v73-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 73 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
