#!/bin/bash
# v104 = v103 + Intel IMSM RAID0 support: mdadm/mdmon in root and initrd;
# initrd assembles the array before waiting for the carrier UUID;
# installer assembles arrays before listing partitions; v104 adds dedicated ANOS ESP. Manifest 80.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v104 plain root from v103"
cp -c "$OUT/v103-root.ext4" "$OUT/v104-plain-root.ext4"
truncate -s $PLAIN "$OUT/v104-plain-root.ext4"

cat > "$OUT/v104-debugfs.cmds" <<'CMDS'
rm /opt/anos/bin/anos-installer.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-installer.py /opt/anos/bin/anos-installer.py
set_inode_field /opt/anos/bin/anos-installer.py mode 0100755
rm /opt/anos/bin/anos-state-guard.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-state-guard.py /opt/anos/bin/anos-state-guard.py
set_inode_field /opt/anos/bin/anos-state-guard.py mode 0100755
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
rm /opt/anos/apps/ai-shell/provider.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/provider.cjs /opt/anos/apps/ai-shell/provider.cjs
set_inode_field /opt/anos/apps/ai-shell/provider.cjs mode 0100644
rm /opt/anos/apps/ai-shell/style.css
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/style.css /opt/anos/apps/ai-shell/style.css
set_inode_field /opt/anos/apps/ai-shell/style.css mode 0100644
rm /opt/anos/apps/ai-shell/workbench.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/workbench.cjs /opt/anos/apps/ai-shell/workbench.cjs
set_inode_field /opt/anos/apps/ai-shell/workbench.cjs mode 0100644
rm /opt/anos/apps/ai-shell/workbench-renderer.js
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/workbench-renderer.js /opt/anos/apps/ai-shell/workbench-renderer.js
set_inode_field /opt/anos/apps/ai-shell/workbench-renderer.js mode 0100644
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
rm /etc/systemd/system/multi-user.target.wants/anos-lab-sshd.service
rm /etc/systemd/system/anos-lab-sshd.service
rm /etc/anos-ssh/sshd_config
rm /etc/anos-ssh/host_ed25519
rm /etc/anos-ssh/authorized_keys
rmdir /etc/anos-ssh
rm /usr/sbin/mdadm
write /tmp/mdadm-files/usr/sbin/mdadm /usr/sbin/mdadm
set_inode_field /usr/sbin/mdadm mode 0100755
rm /usr/sbin/mdmon
write /tmp/mdadm-files/usr/sbin/mdmon /usr/sbin/mdmon
set_inode_field /usr/sbin/mdmon mode 0100755
rm /usr/sbin/mkfs.vfat
write /tmp/dosfstools-files/usr/sbin/mkfs.vfat /usr/sbin/mkfs.vfat
set_inode_field /usr/sbin/mkfs.vfat mode 0100755
rm /opt/anos/apps/ai-shell/startup-metrics.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/startup-metrics.cjs /opt/anos/apps/ai-shell/startup-metrics.cjs
set_inode_field /opt/anos/apps/ai-shell/startup-metrics.cjs mode 0100644
rm /opt/anos/apps/ai-shell/vault-gate.html
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/vault-gate.html /opt/anos/apps/ai-shell/vault-gate.html
set_inode_field /opt/anos/apps/ai-shell/vault-gate.html mode 0100644
rm /opt/anos/apps/ai-shell/vault-gate.js
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/vault-gate.js /opt/anos/apps/ai-shell/vault-gate.js
set_inode_field /opt/anos/apps/ai-shell/vault-gate.js mode 0100644
rm /opt/anos/apps/ai-shell/vault-gate.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/vault-gate.cjs /opt/anos/apps/ai-shell/vault-gate.cjs
set_inode_field /opt/anos/apps/ai-shell/vault-gate.cjs mode 0100644
rm /opt/anos/bin/anos-vault
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-vault.py /opt/anos/bin/anos-vault
set_inode_field /opt/anos/bin/anos-vault mode 0100755
rm /etc/systemd/system/anos-slot-confirm.path
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-slot-confirm.path /etc/systemd/system/anos-slot-confirm.path
set_inode_field /etc/systemd/system/anos-slot-confirm.path mode 0100644
rm /opt/anos/bin/anos-net-splash.py
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-net-splash.py /opt/anos/bin/anos-net-splash.py
set_inode_field /opt/anos/bin/anos-net-splash.py mode 0100755
rm /opt/anos/apps/ai-shell/vault-preload.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/vault-preload.cjs /opt/anos/apps/ai-shell/vault-preload.cjs
set_inode_field /opt/anos/apps/ai-shell/vault-preload.cjs mode 0100644
rm /opt/anos/apps/ai-shell/locales/en.json
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/locales/en.json /opt/anos/apps/ai-shell/locales/en.json
set_inode_field /opt/anos/apps/ai-shell/locales/en.json mode 0100644
rm /opt/anos/apps/ai-shell/locales/ru.json
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/locales/ru.json /opt/anos/apps/ai-shell/locales/ru.json
set_inode_field /opt/anos/apps/ai-shell/locales/ru.json mode 0100644
CMDS
for f in 01-md-raid-creating.rules 63-md-raid-arrays.rules 64-md-raid-assembly.rules 69-md-clustered-confirm-device.rules; do
  cat >> "$OUT/v104-debugfs.cmds" <<CMDS
rm /usr/lib/udev/rules.d/$f
write /tmp/mdadm-files/usr/lib/udev/rules.d/$f /usr/lib/udev/rules.d/$f
set_inode_field /usr/lib/udev/rules.d/$f mode 0100644
CMDS
done
"$DBG" -w -f "$OUT/v104-debugfs.cmds" "$OUT/v104-plain-root.ext4" 2>&1 | tail -3
for f in /usr/sbin/mdadm /usr/sbin/mdmon; do "$DBG" -R "stat $f" "$OUT/v104-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'; done
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v104-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v104-plain-root.ext4" "$OUT/v104-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v104-tree.bin" >> "$OUT/v104-plain-root.ext4"; mv "$OUT/v104-plain-root.ext4" "$OUT/v104-root.ext4"
PAY=$(shasum -a 256 "$OUT/v104-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v103/initrd.img" -o "$OUT/v104-initrd.cpio"
python3 -B lab/patch-initrd-mdadm.py "$OUT/v104-initrd.cpio" "$OUT/v104-initrd-mdadm.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v104-initrd-mdadm.cpio" "$OUT/v104-initrd2.cpio"
zstd -19 -q -f "$OUT/v104-initrd2.cpio" -o "$OUT/v104-initrd.img"
rm -f "$OUT/v104-initrd.cpio" "$OUT/v104-initrd-mdadm.cpio" "$OUT/v104-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v104"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v103/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v104-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v104-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v103/root.ext4" "$OUT/v104-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 104 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
