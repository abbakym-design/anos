#!/bin/sh
# Debian amd64, root. Build in a fresh directory, leaving the input ext4 intact.
set -eu
export LC_ALL=C
source_image=$(realpath "${1:?Expected ext4 file or read-only block device}")
destination=${2:?Expected new output directory}
module=$(realpath "$(dirname "$0")/dracut/91anos-slots")
mkdir "$destination"
destination=$(realpath "$destination")
scratch=$(mktemp -d)
cleanup() {
    if mountpoint -q "$scratch/root/usr/lib/dracut/modules.d/91anos-slots"; then
        umount "$scratch/root/usr/lib/dracut/modules.d/91anos-slots" || exit 1
    fi
    if mountpoint -q "$scratch/root/var/tmp"; then umount "$scratch/root/var/tmp" || exit 1; fi
    if mountpoint -q "$scratch/root"; then umount "$scratch/root" || exit 1; fi
    rm -rf -- "$scratch"
}
trap cleanup EXIT
mkdir "$scratch/root"
image="$destination/root.ext4"
dd if="$source_image" of="$image" bs=4M conv=sparse status=none
size=$(stat -c %s "$image")
test "$size" -gt 0
test "$((size % 4096))" = 0
blocks=$((size / 4096))
veritysetup format --no-superblock --format=1 --hash=sha256 \
    --data-block-size=4096 --hash-block-size=4096 "$image" "$scratch/tree" > "$scratch/format"
digest=$(awk '/^Root hash:/ {print $NF}' "$scratch/format")
salt=$(awk '/^Salt:/ {print $NF}' "$scratch/format")
test "${#digest}" = 64
test "${#salt}" = 64
cat "$scratch/tree" >> "$image"
sha256sum "$image" > "$scratch/sum"
read -r payload _ < "$scratch/sum"
printf '%s %s %s %s\n' "$payload" "$blocks" "$digest" "$salt" > "$scratch/descriptor"
mount -o ro,noload,loop -t ext4 "$image" "$scratch/root"
set -- "$scratch/root/usr/lib/modules/"*
test "$#" = 1
test -s "$1/modules.dep"
cp -R "$module" "$scratch/slot-module"
cp "$scratch/descriptor" "$scratch/slot-module/verity-root"
mount --bind "$scratch/slot-module" "$scratch/root/usr/lib/dracut/modules.d/91anos-slots"
mkdir "$scratch/build"
mount --bind "$scratch/build" "$scratch/root/var/tmp"
dracut --force --no-hostonly --add anos-slots --omit console-setup \
    --sysroot "$scratch/root" --kver "${1##*/}" --kmoddir "$1" "$destination/initrd.img"
lsinitrd -f /etc/anos-verity-root "$destination/initrd.img" > "$scratch/embedded"
cmp "$scratch/descriptor" "$scratch/embedded"
chmod 644 "$destination/initrd.img"
echo "ANOS verity payload $payload"
