#!/bin/sh
set -eu

if [ "$#" -ne 4 ]; then
    echo 'Usage: build-recovery-iso.sh DEBIAN-LIVE.iso BUNDLE_DIR RELEASE_PUBLIC.pem OUTPUT.iso' >&2
    exit 2
fi

scripts=$(cd "$(dirname "$0")" && pwd)
reference=$(realpath "$1")
package=$(realpath "$2")
public_key=$(realpath "$3")
output=$(realpath -m "$4")
test -f "$reference"
test ! -e "$output"
work=$(mktemp -d "$(dirname "$output")/.anos-recovery.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM

install -d "$work/anos-recovery/bundle"
install -m 644 "$scripts/anos-recovery.sh" "$scripts/firmware-package.py" "$work/anos-recovery/"
openssl pkey -pubin -in "$public_key" -pubout > "$work/anos-recovery/firmware-release.pem"
for file in vmlinuz initrd.img root.ext4 manifest.json manifest.sig; do
    install -m 644 "$package/$file" "$work/anos-recovery/bundle/$file"
done
python3 -B "$scripts/firmware-package.py" verify "$work/anos-recovery/bundle" \
    "$work/anos-recovery/firmware-release.pem"

cat > "$work/isolinux.cfg" <<'EOF'
SERIAL 0 115200
SAY ANOS Recovery
DEFAULT recovery
PROMPT 1
TIMEOUT 30
LABEL recovery
    KERNEL /live/vmlinuz
    INITRD /live/initrd.img
    APPEND boot=live components console=ttyS0,115200 console=tty0
EOF
cat > "$work/grub.cfg" <<'EOF'
set default=0
set timeout=3
menuentry "ANOS Recovery" {
    linux /live/vmlinuz boot=live components console=ttyS0,115200 console=tty0
    initrd /live/initrd.img
}
EOF
cat > "$work/anos-recovery/README.txt" <<'EOF'
ANOS Recovery / Debian Live

Open a terminal. Find the UUID of the ext4 partition that holds /ANOS/slots:
  lsblk -f

Inspect the signatures and file hashes on the carrier:
  sudo sh /run/live/medium/anos-recovery/anos-recovery.sh inspect UUID

Restore the release bundled on this medium and select it for ANOS:
  sudo sh /run/live/medium/anos-recovery/anos-recovery.sh restore UUID

Remove this medium before rebooting and choose ANOS in the installed GRUB menu.
EOF

xorriso -indev "$reference" -outdev "$work/recovery.iso" -boot_image any replay \
    -compliance iso_9660_level=3 \
    -map "$work/isolinux.cfg" /isolinux/isolinux.cfg \
    -map "$work/grub.cfg" /boot/grub/grub.cfg \
    -map "$work/anos-recovery" /anos-recovery
ln -T -- "$work/recovery.iso" "$output"
