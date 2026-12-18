# v58: регистрация UEFI boot entry через efibootmgr

В v57 efibootmgr отсутствовал. В v58 в root добавлены пакеты Debian trixie:
efibootmgr 18-2, libefiboot1t64 38-3.1+deb13u1, libefivar1t64 38-3.1+deb13u1
(бинарник /usr/bin/efibootmgr и .so; libpopt уже был).
`image/anos-installer.py`: `register_uefi_boot_entry()` — если `/sys/firmware/efi`
есть, вызывает `efibootmgr --create --disk <родительский диск> --part <N>
--label ANOS --loader \EFI\ANOS\BOOTX64.EFI`; ошибка не фатальна
(fallback EFI/BOOT/BOOTX64.EFI остаётся).

Сборка: gen 297992ff246a02a27af5247b521be4f0de0431ae3dfcd71a839be0acbeb6ec8a,
root 1492f85cc161f4536556db63a4a63cf7dd18c171cb3559d0953246cfd5284ba9.

QEMU/OVMF (installer image v58, target GPT):
3 раздела цели — vdb1 EFI, vdb2 ESP, vdb3 ext4 ANOS; выбран 3 → YES → PIN →
пустой ключ → `Installed slot: 297992ff…` → `UEFI boot entry files:
EFI/ANOS/BOOTX64.EFI` → **`UEFI boot entry 'ANOS' registered in NVRAM.`** →
vault → Installation complete.
Скриншот: evidence/v58-uefi-efibootmgr-qemu.png.

Осталось проверить реальное железо/Secure Boot; NVRAM-запись создана в
эфемерном OVMF-хранилище и после выхода QEMU не сохраняется.
