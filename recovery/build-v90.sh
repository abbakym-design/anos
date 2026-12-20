#!/bin/bash
# v90 = v89 + Intel IMSM RAID0 support: mdadm/mdmon in root and initrd;
# initrd assembles the array before waiting for the carrier UUID;
# installer assembles arrays before listing partitions; v90 adds dedicated ANOS ESP. Manifest 80.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v90 plain root from v89"
cp -c "$OUT/v89-root.ext4" "$OUT/v90-plain-root.ext4"
truncate -s $PLAIN "$OUT/v90-plain-root.ext4"

cat > "$OUT/v90-debugfs.cmds" <<'CMDS'
rm /opt/anos/bin/anos-installer.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-installer.py /opt/anos/bin/anos-installer.py
set_inode_field /opt/anos/bin/anos-installer.py mode 0100755
rm /opt/anos/bin/anos-update.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-update.py /opt/anos/bin/anos-update.py
set_inode_field /opt/anos/bin/anos-update.py mode 0100755
rm /opt/anos/bin/firmware-package
write /Users/Pavel/KIMI/newmain/ANOS-final/image/firmware-package.py /opt/anos/bin/firmware-package
set_inode_field /opt/anos/bin/firmware-package mode 0100755
rm /opt/anos/apps/ai-shell/preload.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/preload.cjs /opt/anos/apps/ai-shell/preload.cjs
set_inode_field /opt/anos/apps/ai-shell/preload.cjs mode 0100644
rm /etc/anos/update.json
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-update.json /etc/anos/update.json
set_inode_field /etc/anos/update.json mode 0100600
rm /etc/udev/rules.d/85-anos-vpn-usb.rules
rm /etc/systemd/system/run-anos-import.mount
rm /opt/anos/apps/ai-shell/main.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/main.cjs /opt/anos/apps/ai-shell/main.cjs
set_inode_field /opt/anos/apps/ai-shell/main.cjs mode 0100644
rm /opt/anos/apps/ai-shell/renderer.js
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/renderer.js /opt/anos/apps/ai-shell/renderer.js
set_inode_field /opt/anos/apps/ai-shell/renderer.js mode 0100644
rm /opt/anos/apps/ai-shell/setup.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/setup.cjs /opt/anos/apps/ai-shell/setup.cjs
set_inode_field /opt/anos/apps/ai-shell/setup.cjs mode 0100644
rm /opt/anos/apps/ai-shell/index.html
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/index.html /opt/anos/apps/ai-shell/index.html
set_inode_field /opt/anos/apps/ai-shell/index.html mode 0100644
rm /opt/anos/services/peripherals/usb_broker.py
write /Users/Pavel/KIMI/newmain/ANOS-final/services/peripherals/usb_broker.py /opt/anos/services/peripherals/usb_broker.py
set_inode_field /opt/anos/services/peripherals/usb_broker.py mode 0100644
rm /opt/anos/apps/ai-shell/peripherals.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/peripherals.cjs /opt/anos/apps/ai-shell/peripherals.cjs
set_inode_field /opt/anos/apps/ai-shell/peripherals.cjs mode 0100644
rm /opt/anos/apps/ai-shell/setup.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/setup.cjs /opt/anos/apps/ai-shell/setup.cjs
set_inode_field /opt/anos/apps/ai-shell/setup.cjs mode 0100644
set_inode_field /etc/anos-ssh mode 040755
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-lab-sshd.conf /etc/anos-ssh/sshd_config
set_inode_field /etc/anos-ssh/sshd_config mode 0100644
write /Users/Pavel/KIMI/newmain/ANOS-final/lab/vm/installer/acer-ab-lab/ssh-host /etc/anos-ssh/host_ed25519
set_inode_field /etc/anos-ssh/host_ed25519 mode 0100600
write /Users/Pavel/.ssh/id_ed25519.pub /etc/anos-ssh/authorized_keys
set_inode_field /etc/anos-ssh/authorized_keys mode 0100600
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-lab-sshd.service /etc/systemd/system/anos-lab-sshd.service
set_inode_field /etc/systemd/system/anos-lab-sshd.service mode 0100644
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
  cat >> "$OUT/v90-debugfs.cmds" <<CMDS
rm /usr/lib/udev/rules.d/$f
write /tmp/mdadm-files/usr/lib/udev/rules.d/$f /usr/lib/udev/rules.d/$f
set_inode_field /usr/lib/udev/rules.d/$f mode 0100644
CMDS
done
"$DBG" -w -f "$OUT/v90-debugfs.cmds" "$OUT/v90-plain-root.ext4" 2>&1 | tail -3
for f in /usr/sbin/mdadm /usr/sbin/mdmon; do "$DBG" -R "stat $f" "$OUT/v90-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'; done
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v90-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v90-plain-root.ext4" "$OUT/v90-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v90-tree.bin" >> "$OUT/v90-plain-root.ext4"; mv "$OUT/v90-plain-root.ext4" "$OUT/v90-root.ext4"
PAY=$(shasum -a 256 "$OUT/v90-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v89/initrd.img" -o "$OUT/v90-initrd.cpio"
python3 -B lab/patch-initrd-mdadm.py "$OUT/v90-initrd.cpio" "$OUT/v90-initrd-mdadm.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v90-initrd-mdadm.cpio" "$OUT/v90-initrd2.cpio"
zstd -19 -q -f "$OUT/v90-initrd2.cpio" -o "$OUT/v90-initrd.img"
rm -f "$OUT/v90-initrd.cpio" "$OUT/v90-initrd-mdadm.cpio" "$OUT/v90-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v90"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v89/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v90-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v90-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v89/root.ext4" "$OUT/v90-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 90 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
