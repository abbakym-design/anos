# ANOS evaluation VM image (QEMU/OVMF)

The GitHub release [`anos-vm`](https://github.com/abbakym-design/anos/releases/tag/anos-vm)
contains a preinstalled, bootable ANOS **v105** disk image for a quick local
evaluation. It is not an installer and not a production distribution.

- Virtual disk: 12 GiB qcow2; one active v105 slot, a 512 MiB `ANOS_ESP` and a
  2 GiB session vault.
- Known PIN: **`1234567890`**. The PIN is public: never put personal data or
  real API keys into this evaluation image.
- No OpenCode key or VPN profile is preloaded. Configure them inside ANOS.
- It is production-signed and can check the normal update channel; updates
  need the usual reboot + PIN confirmation.

## Download

Get these files from the `anos-vm` release and put them in one directory:

- `anos-vm-v105.qcow2.part-00`
- `anos-vm-v105.qcow2.part-01`
- `SHA256SUMS.txt`

Then join and verify (Linux; on macOS use `shasum -a 256 -c SHA256SUMS.txt`):

```sh
cat anos-vm-v105.qcow2.part-* > anos-vm-v105.qcow2
sha256sum -c SHA256SUMS.txt
```

After verification only `anos-vm-v105.qcow2` is needed.

## Boot

Install QEMU with an OVMF x86-64 firmware (for example `qemu-system-x86` and
`ovmf` on Debian/Ubuntu, or `brew install qemu` on macOS). Use the OVMF CODE and
VARS files shipped by QEMU; below are the usual Debian/Ubuntu paths. Copy VARS
to a writable file first — the guest gets no fixed UEFI boot entry from the
vendor and uses the ESP fallback (`EFI/BOOT/BOOTX64.EFI`).

```sh
cp /usr/share/OVMF/OVMF_VARS_4M.fd ./anos-vm-vars.fd
qemu-system-x86_64 -enable-kvm -machine q35 -cpu host -m 4096 -smp 2 \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file=./anos-vm-vars.fd \
  -drive file=anos-vm-v105.qcow2,format=qcow2,if=virtio \
  -device virtio-vga -nic user,model=virtio-net-pci
```

On macOS use `-accel hvf` instead of `-enable-kvm` on Intel; on Apple Silicon
the x86-64 image runs under slow TCG emulation. Adjust the OVMF file paths to
your QEMU installation. Homebrew QEMU 11.2.0 shipped `edk2-x86_64-code.fd` but
no matching x86_64 VARS file in our test; we used the standard
`OVMF_CODE_4M.fd`/`OVMF_VARS_4M.fd` pair from the Ubuntu `ovmf` package with
pflash. Use a CODE+VARS pair from the same OVMF build. Both 4M and non-4M files
work.

Verified on macOS arm64 (25.12.2026, Homebrew QEMU 11.2.0, TCG): downloaded the
two parts, verified their SHA256, joined the qcow2, booted with that OVMF 4M
pair, entered PIN `1234567890`, and reached the English AI Shell.

Wait for the English **Session Vault** screen, enter `1234567890`, and the AI
Shell starts. The text login prompt on the serial console is not needed.
Adding `-snapshot` to QEMU gives a disposable session that leaves the qcow2
unchanged. The disk is 12 GiB virtual (usually about 2.4 GiB on disk as a
compressed qcow2).

This image was verified with a fresh OVMF variable store: ESP fallback → v105
PIN gate → PIN → English AI Shell. It contains no Windows partitions (the
Advanced free-space test used a separate Windows-like target).
