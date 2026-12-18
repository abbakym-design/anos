#!/bin/sh
# Загрузка подписанного носителя ANOS v9 в QEMU (BIOS/GRUB, 2 vCPU, 4 ГиБ).
# Использование: boot-v9.sh /путь/к/anos-v9-carrier.raw /путь/к/каталогу
set -eu
disk=${1:?carrier}
out=${2:?output directory}
here=$(cd "$(dirname "$0")" && pwd)
utm=${ANOS_UTM_APP:-$here/runtime/UTM.app}
export DYLD_FRAMEWORK_PATH="$utm/Contents/Frameworks"
export QEMU_LIB="$DYLD_FRAMEWORK_PATH/qemu-x86_64-softmmu.framework/Versions/A/qemu-x86_64-softmmu"
mkdir -p "$out"
rm -f "$out/monitor.sock"
exec "$here/qemu-launcher" \
    -L "$utm/Contents/Resources/qemu" \
    -machine q35,accel=tcg -cpu max -smp 2 -m 4096 \
    -drive "if=virtio,format=raw,file=$disk" \
    -boot order=c -display none -device virtio-vga \
    -nic "${ANOS_VM_NIC:-user,hostfwd=tcp:127.0.0.1:2299-:22}" \
    -monitor "unix:$out/monitor.sock,server,nowait" \
    -serial "file:$out/serial.log"
