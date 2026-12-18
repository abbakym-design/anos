#!/bin/sh
set -eu

if [ "$#" -ne 3 ] || [ "$(uname -s)" != Linux ] || [ "$(id -u)" -ne 0 ]; then
    echo 'Usage in a Linux build VM as root: build-legacy-iso.sh ANOS.raw DEBIAN-LIVE.iso OUTPUT.iso' >&2
    exit 2
fi

source_disk=$(realpath "$1")
reference_iso=$(realpath "$2")
output=$(realpath -m "$3")
test -f "$reference_iso"
test ! -e "$output"
case "${ANOS_ACCEPTANCE_MEMORY:-normal}" in
    normal) acceptance_options= ;;
    4G)
        case "${ANOS_ACCEPTANCE_MEM_CAP_KIB:-}" in
            ''|*[!0-9]*) echo 'Supply ANOS_ACCEPTANCE_MEM_CAP_KIB from lab/acceptance-memory-cap.py on the target machine' >&2; exit 2 ;;
        esac
        test "$ANOS_ACCEPTANCE_MEM_CAP_KIB" -ge 4194304
        test "$ANOS_ACCEPTANCE_MEM_CAP_KIB" -le 8388608
        acceptance_options="mem=${ANOS_ACCEPTANCE_MEM_CAP_KIB}K"
        ;;
    *) echo 'ANOS_ACCEPTANCE_MEMORY must be normal or 4G' >&2; exit 2 ;;
esac

work=$(mktemp -d "$(dirname "$output")/.anos-legacy.XXXXXX")
esp="$work/esp"
disk_root="$work/root"
loop=
cleanup() {
    if mountpoint -q "$disk_root"; then
        umount "$disk_root"
    fi
    if mountpoint -q "$esp"; then
        umount "$esp"
    fi
    if [ -n "$loop" ]; then
        losetup -d "$loop"
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

mkdir -p "$esp" "$disk_root" "$work/iso/isolinux"
if [ -f "$source_disk" ]; then
    loop=$(losetup --read-only --find --show --partscan "$source_disk")
    source_disk=$loop
else
    test -b "$source_disk"
    test "$(blockdev --getro "$source_disk")" = 1
fi

case "$source_disk" in
    *[0-9]) source_disk="${source_disk}p" ;;
esac
esp_device="${source_disk}1"
root_device="${source_disk}2"
test "$(blkid -p -s TYPE -o value "$esp_device")" = vfat
test "$(blkid -p -s TYPE -o value "$root_device")" = ext4
root_uuid=$(blkid -p -s UUID -o value "$root_device")
mount -o ro,nosuid,nodev,noexec "$esp_device" "$esp"

python3 - "$esp" "$work/iso" <<'PY'
from pathlib import Path
import struct
import sys

esp, destination = map(Path, sys.argv[1:])
images = list((esp / "EFI/Linux").glob("*.efi"))
if len(images) != 1:
    raise SystemExit("Expected one Unified Kernel Image")

data = images[0].read_bytes()
pe, = struct.unpack_from("<I", data, 60)
if data[pe:pe+4] != b"PE\0\0":
    raise SystemExit("Invalid PE signature")

section_count, = struct.unpack_from("<H", data, pe+6)
optional_size, = struct.unpack_from("<H", data, pe+20)
first_section = pe+24+optional_size
sections = {}
for index in range(section_count):
    offset = first_section + index*40
    name, size, _, raw_size, file_offset = struct.unpack_from("<8s4I", data, offset)
    sections[name.rstrip(b"\0")] = data[file_offset:file_offset+min(size, raw_size)]

for section, filename in ((b".linux", "vmlinuz"), (b".initrd", "initrd.img")):
    payload = sections.get(section)
    if not payload:
        raise SystemExit(f"Missing UKI section {section.decode()}")
    (destination / filename).write_bytes(payload)
PY

mount -o ro,nosuid,nodev "$root_device" "$disk_root"
if [ -n "${ANOS_FAST_INITRD:-}" ]; then
    test -f "$ANOS_FAST_INITRD"
    mv "$work/iso/initrd.img" "$work/iso/initrd-generic.img"
    cp "$ANOS_FAST_INITRD" "$work/iso/initrd.img"
fi
firmware_tree="$work/firmware"
firmware_copy="$firmware_tree/usr/lib/firmware"
install -d "$firmware_copy"
for file in "$disk_root"/usr/lib/firmware/b43/*.fw; do
    test -f "$file" || continue
    install -D -m 644 "$file" "$firmware_copy/b43/${file##*/}"
done
for file in regulatory.db regulatory.db.p7s; do
    if chroot "$disk_root" /usr/bin/test -r "/usr/lib/firmware/$file"; then
        chroot "$disk_root" /usr/bin/cat "/usr/lib/firmware/$file" > "$firmware_copy/$file"
    fi
done
umount "$disk_root"
if [ -n "$(ls -A "$firmware_copy")" ]; then
    # Wireless drivers can probe before switch-root. Supply their firmware in initramfs too.
    (cd "$firmware_tree" && find usr/lib/firmware -print0 | cpio --null -o -H newc > "$work/firmware.cpio")
    gzip -n -c "$work/firmware.cpio" >> "$work/iso/initrd.img"
    if [ -f "$work/iso/initrd-generic.img" ]; then
        gzip -n -c "$work/firmware.cpio" >> "$work/iso/initrd-generic.img"
    fi
fi

xorriso -osirrox on -indev "$reference_iso" \
    -extract /isolinux/isolinux.bin "$work/iso/isolinux/isolinux.bin" \
    -extract /isolinux/ldlinux.c32 "$work/iso/isolinux/ldlinux.c32"
head -c 432 "$reference_iso" > "$work/isohdpfx.bin"
boot_console='console=tty0 console=ttyS0,115200'
if [ -n "${ANOS_FAST_INITRD:-}" ]; then
    boot_console='console=tty0 quiet loglevel=3'
fi
cat > "$work/iso/isolinux/isolinux.cfg" <<EOF
SAY ANOS Legacy USB ${acceptance_options}
DEFAULT anos
PROMPT 0
ALLOWOPTIONS 1
NOESCAPE 0
TIMEOUT 1
LABEL anos
    KERNEL /vmlinuz
    INITRD /initrd.img
    APPEND root=UUID=$root_uuid ro rootwait systemd.volatile=state $boot_console $acceptance_options
EOF
if [ -n "${ANOS_FAST_INITRD:-}" ]; then
    cat >> "$work/iso/isolinux/isolinux.cfg" <<EOF
LABEL rescue
    KERNEL /vmlinuz
    INITRD /initrd-generic.img
    APPEND root=UUID=$root_uuid ro rootwait systemd.volatile=state console=tty0 console=ttyS0,115200 $acceptance_options
EOF
fi

root_size=$(blockdev --getsize64 "$root_device")
root_interval="--interval:local_fs:0-$((root_size - 1))::$root_device"
xorriso -as mkisofs -V ANOS_LEGACY -o "$work/image.iso" \
    -isohybrid-mbr "$work/isohdpfx.bin" -partition_offset 16 \
    -b isolinux/isolinux.bin -c isolinux/boot.cat \
    -no-emul-boot -boot-load-size 4 -boot-info-table \
    -append_partition 2 0x83 "$root_interval" "$work/iso"
ln -T -- "$work/image.iso" "$output"
