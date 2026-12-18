# UEFI-установка v56 в QEMU/OVMF — успешно (18.12.2026)

Целевой диск: GPT 8 GB, создан `diskutil image create blank` + `diskutil
partitionDisk`: EFI 209.7 MB (auto), ESP FAT32 255.9 MB, TARGET 7.5 GB
(FAT перед установкой).
Установщик v56 (direct `-kernel … anos.installer=1`), два virtio-диска
(carrier v56 + target). В мастере выбрана `/dev/vdb3` (7.0 GiB TARGET),
YES, PIN 1234567890, пустой ключ.
Итог: `Installed slot: aee9e3f5…`, **`UEFI boot entry files: EFI/ANOS/BOOTX64.EFI`**,
`Vault created`, `Installation complete`.

Затем загрузка только этого GPT-диска через OVMF (`-bios` edk2 из UTM,
`-machine q35,accel=tcg,smm=off`, 2 vCPU, 4 GiB, no kernel/initrd args):
через ~4 мин — **PIN-гейт** (скриншот `evidence/v56-uefi-pin-gate-qemu.png`),
PIN 1234567890 → **«Первый запуск» AI Shell** (`v56-uefi-firstrun-qemu.png`).

Значит: установка на GPT с ESP, запись systemd-boot/loader на ESP и UEFI-загрузка
работают (firmware подхватил EFI/BOOT/BOOTX64.EFI — fallback-путь, без
efibootmgr). efibootmgr/NVRAM-записи не проверялись; Windows раздел не создавался.
