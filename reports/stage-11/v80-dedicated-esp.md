# v80 — отдельный ANOS ESP (E): 100MB Windows ESP переполнен

v79 на S5: D→C→12→SHRINK прошёл; parted с PTY подтверждением сжал
партицию, создал md126p7 ~12GiB; install отформатировал ext4, скопировал
слот f885c1…, затем упал на write_loader:
`OSError: [Errno 28] No space left on device: '…/esp/ANOS/initrd.img'`.
Существующий 100MB Windows ESP (md126p2) не вмещает vmlinuz 12MB + initrd
38.4MB плюс BOOTX64/loader.  Это не сломанный диск; просто мало места.

v80: новый пункт меню **E = prepare ANOS ESP**:
- спрашивает раздел (например md126p6, 15.2GiB «Push Button Reset»),
  `Type FORMAT` → `mkfs.vfat -F 32 -n ANOSESP` → `parted -s md126 set 6 esp on`
  → partprobe/udevadm; в образ добавлен mkfs.vfat (dosfstools 4.2-1.2).
- install(): среди vfat-разделов родителя md126 предпочитает label ANOSESP,
  иначе старый первый vfat (совместимость с QEMU).
- восстановление состояния: p7 уже ext4 (v79 слот); v80 установка его снова
  mkfs и скопирует слот; p6 форматируется в большой FAT32 ESP (данные
  recovery-раздела теряются — это Acer Push Button Reset).
- следующий шаг: v80 → E → выбрать p6 (15.2GiB) → FORMAT → затем выбрать p7
  (~12GiB) → YES → PIN → ключ → установка.

v80 gen b6a88579ee55ce2ac27b3b7471ae298ad5dcd93bccd7eb8adf05369381d5ce1b,
root ebcd4046245d388956e6c0c667c4bdca61f38195058f4e4197820fdd0949f094,
installer sha cd47f68d8713c4677950e5e9e432e95442aeb7be01c4e22f6aaa97c38ad9231d.
