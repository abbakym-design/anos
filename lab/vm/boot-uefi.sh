#!/bin/sh
set -eu
cd "$(dirname "$0")"
mode=${1:---iso}
case "$mode" in
    --iso) image=${2:-/Users/Pavel/Downloads/debian-live-13.8.0-amd64-gnome.iso} ;;
    --disk) image=${2:?Укажите абсолютный путь к raw-образу} ;;
    *) echo 'Использование: boot-uefi.sh --iso [абсолютный путь] | --disk абсолютный-путь' >&2; exit 2 ;;
esac
test -f "$image"
default_utm=/Volumes/UTM/UTM.app
if [ -d "$PWD/runtime/UTM.app/Contents/Frameworks" ]; then
    default_utm="$PWD/runtime/UTM.app"
fi
utm=${ANOS_UTM_APP:-$default_utm}
resources="$utm/Contents/Resources/qemu"
export DYLD_FRAMEWORK_PATH="$utm/Contents/Frameworks"
export QEMU_LIB="$DYLD_FRAMEWORK_PATH/qemu-x86_64-softmmu.framework/Versions/A/qemu-x86_64-softmmu"
scratch=$(mktemp -d "${TMPDIR:-/tmp}/anos-uefi.XXXXXX")
trap 'rm -f "$scratch/bios.fd"; rmdir "$scratch"' EXIT
python3 - "$resources" "$scratch/bios.fd" <<'PY'
from pathlib import Path
import sys

resources, target = map(Path, sys.argv[1:])
code = (resources / "edk2-x86_64-code.fd").read_bytes()
variables = (resources / "edk2-i386-vars.fd").read_bytes()
variable_space = 4 * 1024**2 - len(code)
if len(variables) > variable_space:
    raise SystemExit("Unexpected EDK2 ROM size")
target.write_bytes(variables.ljust(variable_space, b"\xff") + code)
PY
if [ "$mode" = '--iso' ]; then
    set -- -drive "file=$image,format=raw,media=cdrom,readonly=on" -boot order=d
else
    set -- -drive "file=$image,format=raw,if=virtio,snapshot=on" -boot order=c
    set -- "$@" -device virtio-rng-pci -smbios \
        'type=11,value=io.systemd.stub.kernel-cmdline-extra=console=ttyS0,,115200 systemd.default_device_timeout_sec=600s systemd.journald.forward_to_console=1'
fi
./qemu-launcher -L "$resources" -machine q35,accel=tcg,smm=off -cpu Nehalem -smp 2 -m 4096 \
    -bios "$scratch/bios.fd" -nic none -display none -device virtio-vga \
    -serial "file:${ANOS_VM_SERIAL_LOG:-uefi-boot.log}" -monitor stdio "$@"
