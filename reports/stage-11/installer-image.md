# Установочный UEFI-образ (v56) и прогон через OVMF

Образ 6 GB (`/tmp/anos-installer-v56.img`): GPT, EFI 209.7 MB (systemd-boot
`EFI/BOOT/BOOTX64.EFI`, `loader/loader.conf`, `loader/entries/an-installer.conf`,
`/ANOS/vmlinuz`, `/ANOS/initrd.img`), раздел ANOSCARRIER 5.8 GB с ext4
(слот v56 aee9e3f5…). Loader-entry: `anos.installer=1`, carrier UUID 1111…,
gen aee9…, root 5a9e….

Запуск в OVMF без -kernel/-append → systemd-boot → меню
«ANOS installer — English wizard» (`evidence/v56-uefi-installer-image-menu-qemu.png`).
Затем с добавленным целевым диском `/tmp/v56targetgpt.img` — в списке было
4 раздела:
1) /dev/vda1 0.2 GiB vfat EFI ← **ESP самого установочного носителя** (баг!)
2) /dev/vdb1 0.2 GiB vfat EFI
3) /dev/vdb2 0.2 GiB vfat ESP
4) /dev/vdb3 7.0 GiB ext4 ANOS

Выбран 4 → YES → PIN 1234567890 → пустой ключ → mkfs → slot aee9… →
`UEFI boot entry files: EFI/ANOS/BOOTX64.EFI` → Vault created →
Installation complete (`evidence/v56-uefi-installer-install-complete-qemu.png`).
Т.е. образ сам грузит мастер и умеет ставить систему через UEFI.

## Найденный баг и v57

`targets()` исключал только смонтированный carrier (vda2), но его ESP (vda1)
попадал в список и мог быть выбран для форматирования. В v57: `targets()`
пропускает весь диск, на котором есть live-раздел.
Сборка v57: gen d7711fbde8b6e59021e7ce7d785c3b7cb72c67d8b7374df350139024035e3cfe,
root 568039f5118e99355a5d6019b9ef13771dac16cf081ae350b0ed522b2ff703f0.
Образ на v57 ещё не пересобран/не перепроверен.
