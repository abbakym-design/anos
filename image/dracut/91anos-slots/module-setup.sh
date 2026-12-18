#!/bin/bash

check() { return 0; }
depends() { echo "systemd dm"; }

installkernel() {
    instmods loop dm_mod dm_verity ext4
}

install() {
    if [[ -f "$moddir/verity-root" ]]; then
        inst_simple "$moddir/verity-root" /etc/anos-verity-root
    fi
    inst_multiple mount umount losetup blockdev dmsetup sha256sum udevadm modprobe
    inst_simple "$moddir/attach-root.sh" /usr/libexec/anos-attach-slot
    inst_simple "$moddir/anos-slot-root.service" "$systemdsystemunitdir/anos-slot-root.service"
    mkdir -p "$initdir/$systemdsystemunitdir/initrd.target.wants"
    ln_r "$systemdsystemunitdir/anos-slot-root.service" \
        "$systemdsystemunitdir/initrd.target.wants/anos-slot-root.service"
}
