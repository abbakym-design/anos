#!/bin/sh
# Run as root on the Acer. Output only to RAM; does not change the boot medium.
set -eu
test "$(hostname)" = anos-acer
test "$(id -u)" = 0
install -d /run/anos-boot-candidate/tmp
nice -n 10 dracut --force --hostonly --hostonly-mode sloppy \
    --no-hostonly-cmdline --hostonly-nics '' \
    --omit 'network network-manager network-legacy ifcfg systemd-networkd resume' \
    --add-drivers 'xhci_pci xhci_hcd ehci_pci ehci_hcd uhci_hcd usb_storage uas ext4 virtio_pci virtio_blk virtio_gpu' \
    --include /usr/lib/firmware/b43 /usr/lib/firmware/b43 \
    --gzip --nostrip --tmpdir /run/anos-boot-candidate/tmp \
    /run/anos-boot-candidate/initrd-hostonly.img "$(uname -r)"
