#!/bin/sh
set -eu

if [ "$#" -ne 2 ] || [ "$(id -u)" -ne 0 ]; then
    echo "Usage as root: sh $0 {inspect|restore} ANOS_CARRIER_UUID" >&2
    exit 2
fi
case "$1" in
    inspect) mode=inspect; options=ro,noload,nosuid,nodev,noexec ;;
    restore) mode=recover; options=rw,nosuid,nodev,noexec ;;
    *) exit 2 ;;
esac
uuid=$2
if ! printf '%s\n' "$uuid" | LC_ALL=C grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'; then
    echo 'Enter the ext4 UUID shown by lsblk -f.' >&2
    exit 2
fi

medium=$(dirname "$(realpath "$0")")
tool=$medium/firmware-package.py
key=$medium/firmware-release.pem
package=$medium/bundle
device=$(blkid -c /dev/null -t "UUID=$uuid" -o device)
if [ ! -b "$device" ] || [ "$(blkid -p -s TYPE -o value "$device")" != ext4 ]; then
    echo 'Expected exactly one ext4 device with the specified UUID.' >&2
    exit 1
fi
if findmnt -rn -S "$device" >/dev/null; then
    echo 'Unmount the ANOS carrier before running recovery.' >&2
    exit 1
fi

if [ "$mode" = recover ]; then
    python3 -B "$tool" verify "$package" "$key"
fi

point=$(mktemp -d /run/anos-recovery.XXXXXX)
mounted=no
cleanup() {
    status=$?
    trap - EXIT
    if [ "$mounted" = yes ] && ! umount "$point"; then
        exit 1
    fi
    rmdir "$point"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
mount -t ext4 -o "$options" "$device" "$point"
mounted=yes
if [ "$mode" = inspect ]; then
    python3 -B "$tool" inspect "$point" "$key"
else
    python3 -B "$tool" recover "$point" "$package" "$key"
    python3 -B "$tool" inspect "$point" "$key"
fi
