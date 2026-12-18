#!/bin/bash
# v64 = v62 + 10GiB install guard, efibootmgr BootOrder (ANOS first), optional grub-editenv for systemd-boot.
# v62 = v61 without invalid carrier fstab; firmware-package mounts ESP from vfat scan.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$PWD/image/out"
SALT=7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e
DBG=/Users/Pavel/hb/opt/e2fsprogs/sbin/debugfs
PLAIN=3026444288

echo "== v64 plain root from v62"
cp -c "$OUT/v62-root.ext4" "$OUT/v64-plain-root.ext4"
truncate -s $PLAIN "$OUT/v64-plain-root.ext4"

cat > "$OUT/v64-debugfs.cmds" <<EOF
rm /etc/systemd/system/anos-kiosk.service
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-kiosk-generic.service /etc/systemd/system/anos-kiosk.service
set_inode_field /etc/systemd/system/anos-kiosk.service mode 0100644
rm /opt/anos/apps/ai-shell/main.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/main.cjs /opt/anos/apps/ai-shell/main.cjs
set_inode_field /opt/anos/apps/ai-shell/main.cjs mode 0100644
rm /opt/anos/apps/ai-shell/preload.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/preload.cjs /opt/anos/apps/ai-shell/preload.cjs
set_inode_field /opt/anos/apps/ai-shell/preload.cjs mode 0100644
rm /opt/anos/apps/ai-shell/renderer.js
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/renderer.js /opt/anos/apps/ai-shell/renderer.js
set_inode_field /opt/anos/apps/ai-shell/renderer.js mode 0100644
rm /opt/anos/apps/ai-shell/index.html
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/index.html /opt/anos/apps/ai-shell/index.html
set_inode_field /opt/anos/apps/ai-shell/index.html mode 0100644
rm /opt/anos/apps/ai-shell/style.css
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/style.css /opt/anos/apps/ai-shell/style.css
set_inode_field /opt/anos/apps/ai-shell/style.css mode 0100644
rm /opt/anos/apps/ai-shell/canvas.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/canvas.cjs /opt/anos/apps/ai-shell/canvas.cjs
set_inode_field /opt/anos/apps/ai-shell/canvas.cjs mode 0100644
rm /opt/anos/apps/ai-shell/vault-gate.css
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/vault-gate.css /opt/anos/apps/ai-shell/vault-gate.css
set_inode_field /opt/anos/apps/ai-shell/vault-gate.css mode 0100644
rm /opt/anos/apps/ai-shell/web-tabs.cjs
write /Users/Pavel/KIMI/newmain/ANOS-final/apps/ai-shell/web-tabs.cjs /opt/anos/apps/ai-shell/web-tabs.cjs
set_inode_field /opt/anos/apps/ai-shell/web-tabs.cjs mode 0100644
rm /opt/anos/services/mcp/browser/server.py
write /Users/Pavel/KIMI/newmain/ANOS-final/services/mcp/browser/server.py /opt/anos/services/mcp/browser/server.py
set_inode_field /opt/anos/services/mcp/browser/server.py mode 0100644
rm /opt/anos/agent/opencode/opencode.json
write /Users/Pavel/KIMI/newmain/ANOS-final/agent/opencode/opencode.json /opt/anos/agent/opencode/opencode.json
set_inode_field /opt/anos/agent/opencode/opencode.json mode 0100644
rm /opt/anos/bin/anos-vault
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-vault.py /opt/anos/bin/anos-vault
set_inode_field /opt/anos/bin/anos-vault mode 0100755
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-update.py /opt/anos/bin/anos-update.py
set_inode_field /opt/anos/bin/anos-update.py mode 0100755
rm /opt/anos/bin/anos-installer.py
rm /opt/anos/bin/firmware-package
write /Users/Pavel/KIMI/newmain/ANOS-final/image/firmware-package.py /opt/anos/bin/firmware-package
set_inode_field /opt/anos/bin/firmware-package mode 0100755
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-installer.py /opt/anos/bin/anos-installer.py
set_inode_field /opt/anos/bin/anos-installer.py mode 0100755
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-audio.service /etc/systemd/system/anos-audio.service
set_inode_field /etc/systemd/system/anos-audio.service mode 0100644
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-update-check.service /etc/systemd/system/anos-update-check.service
set_inode_field /etc/systemd/system/anos-update-check.service mode 0100644
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-update-check.timer /etc/systemd/system/anos-update-check.timer
set_inode_field /etc/systemd/system/anos-update-check.timer mode 0100644
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-installer.service /etc/systemd/system/anos-installer.service
set_inode_field /etc/systemd/system/anos-installer.service mode 0100644
rm /opt/anos/apps/ai-shell/browser.cjs
rm /opt/anos/tests/fixtures/catalog.html
rm /opt/anos/tests/fixtures/catalog.js
write /tmp/efi-add/usr/bin/efibootmgr /usr/bin/efibootmgr
set_inode_field /usr/bin/efibootmgr mode 0100755
write /tmp/efi-add/usr/lib/x86_64-linux-gnu/libefiboot.so.1.38 /usr/lib/x86_64-linux-gnu/libefiboot.so.1.38
set_inode_field /usr/lib/x86_64-linux-gnu/libefiboot.so.1.38 mode 0100644
write /tmp/efi-add/usr/lib/x86_64-linux-gnu/libefiboot.so.1.38 /usr/lib/x86_64-linux-gnu/libefiboot.so.1
set_inode_field /usr/lib/x86_64-linux-gnu/libefiboot.so.1 mode 0100644
write /tmp/efi-add/usr/lib/x86_64-linux-gnu/libefivar.so.1.38 /usr/lib/x86_64-linux-gnu/libefivar.so.1.38
set_inode_field /usr/lib/x86_64-linux-gnu/libefivar.so.1.38 mode 0100644
write /tmp/efi-add/usr/lib/x86_64-linux-gnu/libefivar.so.1.38 /usr/lib/x86_64-linux-gnu/libefivar.so.1
set_inode_field /usr/lib/x86_64-linux-gnu/libefivar.so.1 mode 0100644

rm /etc/locale.conf
write /Users/Pavel/KIMI/newmain/ANOS-final/image/anos-locale.conf /etc/locale.conf
set_inode_field /etc/locale.conf mode 0100644

EOF
"$DBG" -w -f "$OUT/v64-debugfs.cmds" "$OUT/v64-plain-root.ext4" 2>&1 | tail -3

echo "== clean checks"
"$DBG" -R "ls /etc/systemd/system/multi-user.target.wants" "$OUT/v64-plain-root.ext4" 2>/dev/null | grep -c anos-lab-sshd || true
"$DBG" -R "ls /etc/systemd/system" "$OUT/v64-plain-root.ext4" 2>/dev/null | grep -c anos-lab-sshd || true
"$DBG" -R "ls /etc" "$OUT/v64-plain-root.ext4" 2>/dev/null | grep -c anos-ssh || true
"$DBG" -R "ls -l /etc/systemd/system/ssh.service" "$OUT/v64-plain-root.ext4" 2>/dev/null | tail -1
echo "== checks"
"$DBG" -R "stat /opt/anos/bin/anos-state.py" "$OUT/v64-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:|User:'
"$DBG" -R "stat /usr/local/bin/anos-state" "$OUT/v64-plain-root.ext4" 2>/dev/null | head -4
"$DBG" -R "stat /etc/systemd/system/anos-state.service" "$OUT/v64-plain-root.ext4" 2>/dev/null | grep -E 'Inode:|Mode:'
"$DBG" -R "cat /opt/anos/agent/opencode/opencode.json" "$OUT/v64-plain-root.ext4" 2>/dev/null | grep -c 'anos-state' | sed 's/^/anos-state mentions in prompt: /'
/Users/Pavel/hb/opt/e2fsprogs/sbin/e2fsck -fn "$OUT/v64-plain-root.ext4" 2>&1 | tail -1

T=$(python3 -B lab/verity-tree-native.py "$OUT/v64-plain-root.ext4" "$OUT/v64-tree.bin" "$SALT")
echo "$T"
DB=$(echo "$T" | sed -n 's/.*data_blocks=\([0-9]*\).*/\1/p'); RH=$(echo "$T" | sed -n 's/.*root_hash=\([a-f0-9]*\).*/\1/p')
cat "$OUT/v64-tree.bin" >> "$OUT/v64-plain-root.ext4"; mv "$OUT/v64-plain-root.ext4" "$OUT/v64-root.ext4"
PAY=$(shasum -a 256 "$OUT/v64-root.ext4" | awk '{print $1}'); echo "PAY=$PAY"

zstd -d -q -f "$OUT/anos-acer-ab-v62/initrd.img" -o "$OUT/v64-initrd.cpio"
ANOS_PAYLOAD_SHA256="$PAY" ANOS_DATA_BLOCKS="$DB" ANOS_ROOT_HASH="$RH" ANOS_VERITY_SALT="$SALT" \
  python3 -B lab/fix-initrd-descriptor.py "$OUT/v64-initrd.cpio" "$OUT/v64-initrd2.cpio"
zstd -19 -q -f "$OUT/v64-initrd2.cpio" -o "$OUT/v64-initrd.img"
rm -f "$OUT/v64-initrd.cpio" "$OUT/v64-initrd2.cpio"

PKG="$OUT/anos-acer-ab-v64"; rm -rf "$PKG"; mkdir -p "$PKG"
cp -c "$OUT/anos-acer-ab-v62/vmlinuz" "$PKG/vmlinuz"
cp -c "$OUT/v64-initrd.img" "$PKG/initrd.img"
cp -c "$OUT/v64-root.ext4" "$PKG/root.ext4"
python3 -B lab/make-root-delta.py "$OUT/anos-acer-ab-v62/root.ext4" "$OUT/v64-root.ext4" "$PKG/root.delta.gz"
python3 -B image/firmware-package.py manifest "$PKG" 64 > "$PKG/manifest.json"
openssl pkeyutl -sign -rawin -inkey lab/vm/installer/acer-ab-lab/release-private.pem -in "$PKG/manifest.json" -out "$PKG/manifest.sig"
python3 -B image/firmware-package.py verify "$PKG" lab/vm/installer/acer-ab-lab/release-public.pem
cat "$PKG/manifest.json"; ls -la "$PKG"
