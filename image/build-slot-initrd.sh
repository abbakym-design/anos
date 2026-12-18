#!/bin/sh
set -eu

if [ "$#" -ne 2 ] || [ "$(uname -s)" != Linux ]; then
    echo 'Usage on Linux: sh image/build-slot-initrd.sh DISK_IMAGE OUTPUT_INITRD' >&2
    exit 2
fi
if [ "$(id -u)" -ne 0 ]; then
    echo 'Build the slot initrd as root so the disk image can be mounted.' >&2
    exit 1
fi

disk=$(realpath -- "$1")
output_dir=$(dirname -- "$2")
mkdir -p -- "$output_dir"
output_dir=$(realpath -- "$output_dir")
output=$output_dir/$(basename -- "$2")
test -f "$disk"
test "$disk" != "$output"

work=$(mktemp -d)
sysroot=$work/sysroot
mkdir "$sysroot"
loop=
mounted=no
cleanup() {
    status=$?
    trap - EXIT HUP INT TERM
    if [ "$mounted" = yes ]; then
        umount "$sysroot" || status=1
    fi
    if [ -n "$loop" ]; then
        losetup -d "$loop" || status=1
    fi
    rmdir "$sysroot" "$work" 2>/dev/null || true
    exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

loop=$(losetup --find --show --partscan "$disk")
udevadm settle
root_partitions=$(lsblk --list --noheadings --paths --output NAME,FSTYPE "$loop" |
    awk '$2 == "ext4" { print $1 }')
set -- $root_partitions
if [ "$#" -ne 1 ]; then
    echo "Expected one ext4 root partition in $disk; found $#" >&2
    exit 1
fi
root_partition=$1
mount -t ext4 -o rw,nosuid,nodev "$root_partition" "$sysroot"
mounted=yes

modules=$sysroot/usr/lib/modules
test -d "$modules"
kver=
for path in "$modules"/*; do
    [ -d "$path" ] || continue
    if [ -n "$kver" ]; then
        echo 'Expected exactly one installed kernel in the ANOS root.' >&2
        exit 1
    fi
    kver=${path##*/}
done
test -n "$kver"
test -s "$modules/$kver/modules.dep"
test -x "$sysroot/usr/lib/dracut/modules.d/91anos-slots/module-setup.sh"

if [ "${ANOS_ACER_SLOT_LAB:-0}" = 1 ]; then
    if ! find "$modules/$kver" -name 'b43.ko*' -print -quit | grep -q .; then
        echo 'Acer A/B Lab requires the b43 module in the slot kernel.' >&2
        exit 1
    fi
    set -- "$sysroot/usr/lib/firmware/b43/"*.fw
    test -s "$1"
fi

dracut --force --no-hostonly --add anos-slots --omit console-setup \
    --sysroot "$sysroot" --kver "$kver" --kmoddir "$modules/$kver" "$output"
chmod 644 "$output"
echo "Built slot initrd for kernel $kver: $output"
