#!/bin/sh
# Read-only boot of the acceptance ISO; no host or installed guest disk attached.
set -eu
image=$(cd "$(dirname "${1:?Usage: boot-legacy-acceptance.sh ISO}")" && pwd)/$(basename "$1")
test -f "$image"
cd "$(dirname "$0")"
default_utm=/Volumes/UTM/UTM.app
if [ -d "$PWD/runtime/UTM.app/Contents/Frameworks" ]; then
    default_utm="$PWD/runtime/UTM.app"
fi
utm=${ANOS_UTM_APP:-$default_utm}
export DYLD_FRAMEWORK_PATH="$utm/Contents/Frameworks"
export QEMU_LIB="$DYLD_FRAMEWORK_PATH/qemu-x86_64-softmmu.framework/Versions/A/qemu-x86_64-softmmu"
ssh_port=${ANOS_VM_SSH_PORT:-22069}
case "$ssh_port" in ''|*[!0-9]*) echo 'Invalid ANOS_VM_SSH_PORT' >&2; exit 2 ;; esac
exec ./qemu-launcher -L "$utm/Contents/Resources/qemu" \
    -machine q35,accel=tcg,max-ram-below-4g=3G -cpu Nehalem -smp 2 -m 4096 \
    -name ANOS-Acceptance -display none -device virtio-vga,addr=02.0 -device qemu-xhci \
    -drive "if=none,id=stick,file=$image,format=raw,readonly=on" \
    -device usb-storage,drive=stick,bootindex=1 \
    -nic "user,id=acceptanceNet,net=192.168.50.0/24,host=192.168.50.2,dhcpstart=192.168.50.15,hostfwd=tcp:127.0.0.1:$ssh_port-:22" \
    -serial "file:${ANOS_VM_SERIAL_LOG:-legacy-acceptance.log}" -monitor stdio
