#!/bin/bash
# Write the verified ANOS installer image to an external USB whole disk (macOS).
# Run as administrator.  Options are read from the environment.
set -euo pipefail

IMG="${ANOS_IMG:-/Users/Pavel/KIMI/newmain/ANOS-final/image/out/anos-installer-v78.img}"
DISK="${ANOS_DISK:-/dev/disk4}"
RAWDEV="/dev/r${DISK#/dev/}"
EXPECT="54e4e76dbdfdc9a2b23047e5b4d058eee22295420abed4dd300d38cf5eb069ae"

[ -f "$IMG" ] || { echo "NO_IMAGE $IMG"; exit 2; }
[ -c "$RAWDEV" ] || { echo "NO_RAWDEV $RAWDEV"; exit 2; }
if ! diskutil info "$DISK" | grep -q 'Removable Media: *Removable'; then
    echo "REFUSE: $DISK is not removable media"; exit 3
fi

echo "Writing $IMG -> $RAWDEV ..."
diskutil unmountDisk "$DISK" >/dev/null 2>&1 || true
dd if="$IMG" of="$RAWDEV" bs=4194304 2>&1 || { echo "DD_FAILED"; exit 4; }
sync
SIZE=$(stat -f%z "$IMG")
GOT=$(dd if="$RAWDEV" bs=1048576 2>/dev/null | head -c "$SIZE" | shasum -a 256 | awk '{print $1}')
echo "expected $EXPECT"
echo "got      $GOT"
if [ "$GOT" != "$EXPECT" ]; then
    echo "VERIFY_FAIL"
    exit 5
fi
echo "VERIFY_OK"
diskutil eject "$DISK" >/dev/null 2>&1 || true
echo "EJECTED $DISK — remove the USB stick and plug it into Aspire S5."
