#!/bin/sh
set -efu
umask 077

generation=
carrier=
root_hash=
IFS=' ' read -r cmdline < /proc/cmdline
for arg in $cmdline; do
    case "$arg" in
        anos.generation=*) test -z "$generation"; generation=${arg#*=} ;;
        anos.carrier=*) test -z "$carrier"; carrier=${arg#*=} ;;
        anos.root_sha256=*) test -z "$root_hash"; root_hash=${arg#*=} ;;
    esac
done
case "$generation:$root_hash" in *[!a-f0-9:]*) exit 1 ;; esac
test "${#generation}" -eq 64
test "${#root_hash}" -eq 64
case "$carrier" in ''|*[!a-f0-9A-F-]*) exit 1 ;; esac
test "${#carrier}" -eq 36

device=/dev/disk/by-uuid/$carrier
point=/run/anos-firmware
# Assembling a firmware/Intel (IMSM) RAID array makes the carrier partition
# and its UUID visible.  No-op on ordinary disks.
if [ -x /usr/sbin/mdadm ]; then
    /usr/sbin/mdadm --assemble --scan --run >/dev/null 2>&1 || true
    # mdadm may make md126 active without its partition children; rescan so
    # /dev/disk/by-uuid/<carrier> appears for the mounted ANOS carrier.
    # set -f (noglob) is active at the top of this script; re-enable globbing
    # for this loop and restore it afterwards.
    set +f
    for md in /sys/block/md*; do
        test -e "$md" || continue
        mddev=/dev/${md##*/}
        test -b "$mddev" || continue
        if [ -x /usr/bin/partx ]; then
            /usr/bin/partx -a "$mddev" >/dev/null 2>&1 || true
            /usr/bin/partx -u "$mddev" >/dev/null 2>&1 || true
        fi
        blockdev --rereadpt "$mddev" >/dev/null 2>&1 || true
    done
    set -f
    udevadm trigger --action=change --subsystem-match=block >/dev/null 2>&1 || true
    udevadm settle --timeout=20 || true
fi
if ! udevadm wait --timeout=30 "$device"; then
    {
        printf '\033[2J\033[H'
        echo "ANOS ATTACH ERROR: carrier device missing: $device"
        echo "--- /proc/mdstat"
        cat /proc/mdstat
        echo "--- /dev/md*"
        ls -l /dev/md* 2>&1
        echo "--- /dev/disk/by-uuid"
        ls /dev/disk/by-uuid 2>&1
        echo "--- /proc/partitions"
        cat /proc/partitions
    } > /dev/console
    sleep 600
    exit 1
fi
mkdir -m 0700 "$point"
mount -t ext4 -o ro,nosuid,nodev,noexec "$device" "$point"
loop=
attached=no
cleanup() {
    if [ "$attached" = no ]; then
        if [ -n "$loop" ]; then losetup -d "$loop"; fi
        umount "$point"
    fi
}
trap cleanup EXIT

directory=$point/ANOS/slots/$generation
for path in "$point/ANOS" "$point/ANOS/slots" "$directory"; do
    test -d "$path" && test ! -L "$path"
done
image=$directory/root.ext4
test -f "$image" && test ! -L "$image"
modprobe loop
modprobe dm_mod
loop=$(losetup --find --show --read-only "$image")
sectors=$(blockdev --getsz "$loop")
read -r hash_started _ < /proc/uptime
if [ -f /etc/anos-verity-root ]; then
    # The signed initrd pins the hash tree and the corresponding package payload.
    read -r payload blocks digest salt < /etc/anos-verity-root
    test "$payload" = "$root_hash"
    case "$blocks" in ''|0*|*[!0-9]*) exit 1 ;; esac
    test "$blocks" -le 2097152
    test "$((blocks * 8))" -lt "$sectors"
    case "$digest$salt" in *[!0-9a-f]*) exit 1 ;; esac
    test "${#digest}" -eq 64
    test "${#salt}" -eq 64
    modprobe dm_verity
    dmsetup create anos-root --readonly --table \
        "0 $((blocks * 8)) verity 1 $loop $loop 4096 4096 $blocks $blocks sha256 $digest $salt"
    echo "ANOS_ROOT_VERITY=active"
else
    printf '%s  %s\n' "$root_hash" "$image" | sha256sum --check --status
    dmsetup create anos-root --readonly --table "0 $sectors linear $loop 0"
fi
attached=yes
read -r hash_finished _ < /proc/uptime
verification="ANOS_ROOT_VERIFY_UPTIME=$hash_started..$hash_finished"
if [ -w /dev/kmsg ]; then
    printf '<6>%s\n' "$verification" > /dev/kmsg
fi
echo "$verification"
echo "ANOS verified root attached for $generation"
