#!/bin/sh
set -eu
cd "$(dirname "$0")"
default_utm=/Volumes/UTM/UTM.app
if [ -d "$PWD/runtime/UTM.app/Contents/Frameworks" ]; then
    default_utm="$PWD/runtime/UTM.app"
fi
utm=${ANOS_UTM_APP:-$default_utm}
iso=${ANOS_DEBIAN_ISO:-/Users/Pavel/Downloads/debian-live-13.8.0-amd64-gnome.iso}
vm_disk=${ANOS_VM_DISK:-debian.raw}
resources="$utm/Contents/Resources/qemu"
export DYLD_FRAMEWORK_PATH="$utm/Contents/Frameworks"
export QEMU_LIB="$DYLD_FRAMEWORK_PATH/qemu-x86_64-softmmu.framework/Versions/A/qemu-x86_64-softmmu"
case "${1:-}" in
    --disk)
        set -- -boot order=c
        ;;
    --install)
        set -- -drive "file=$iso,media=cdrom,format=raw,readonly=on" \
            -kernel installer/vmlinuz -initrd installer/initrd.gz -no-reboot \
            -append "auto=true priority=critical console=ttyS0,115200n8 DEBIAN_FRONTEND=text"
        ;;
    *)
        set -- -drive "file=$iso,media=cdrom,format=raw,readonly=on" -boot order=d
        ;;
esac
if [ -n "${ANOS_VM_PAYLOAD:-}" ]; then
    set -- -drive "file=$ANOS_VM_PAYLOAD,media=cdrom,format=raw,readonly=on" "$@"
fi
if [ -n "${ANOS_VM_EXTRA_DISK:-}" ]; then
    set -- -drive "if=virtio,format=raw,file=$ANOS_VM_EXTRA_DISK" "$@"
fi
if [ "${ANOS_VM_SERIAL:-}" = "stdio" ]; then
    set -- -serial mon:stdio "$@"
elif [ "${ANOS_VM_SERIAL:-}" = "none" ]; then
    set -- -monitor none -serial none "$@"
else
    set -- -monitor stdio -serial file:serial.log "$@"
fi
exec ./qemu-launcher \
    -L "$resources" -machine q35,accel=tcg -cpu max -smp 4 -m 8192 \
    -drive "if=virtio,format=raw,file=$vm_disk,discard=unmap,detect-zeroes=unmap" \
    -name ANOS-Debian -display "${ANOS_VM_DISPLAY:-none}" -device virtio-vga \
    -nic "${ANOS_VM_NIC:-none}" "$@"
