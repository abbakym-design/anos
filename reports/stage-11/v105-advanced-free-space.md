# v105 — Advanced: установка в свободное место рядом с Windows

## Что добавлено

- В Advanced-меню (`Select partition number`) новaя команда **F = use free space**.
- `free_spaces()` читает `parted -m -s <disk> unit s print free` для
  дисков/массивов (md, sda, nvme…), отличных от live-носителя. Показываются
  только диапазоны, в которых после выравнивания 1 MiB помещаются
  отдельный ESP 512 MiB + carrier не меньше 10 GiB (итого ≥ 11 GiB).
- Выбор диапазона: `F` → номер диапазона → предупреждение → ввод `CREATE`.
  `create_free_space()` создаёт в этом незанятом месте GPT-разделы:
  `ANOS_ESP` (FAT32, 512 MiB, флаг esp) и `ANOS` (ext4).
  Существующие разделы (включая Windows и его ESP) не форматируются.
- Затем вызывается штатный `install()`: один и тот же слот/`boot.cfg`,
  отдельный ANOS ESP (метка ANOSESP предпочитается), vault, systemd-boot,
  UEFI NVRAM entry. ESP не переполняется файлами Windows ESP.

## QEMU-проверка (25.12, v105)

Target 16 GiB GPT: p1 `WINESP` 256 MiB vfat, p2 `Windows` 4 GiB ext4
(симуляция Windows-раздела; реальный NTFS/BCD не создавались), остальное
12.0 GiB unallocated.

Пройдено через экран:

1. Install mode → `2` (Advanced) → `f` (free space). Показан
   `/dev/vdb 12.0 GiB`.
2. Выбор → предупреждение «existing partitions are NOT changed»,
   ESP 512 MiB + carrier 11.5 GiB → `CREATE`.
3. Созданы `/dev/vdb3` ANOS_ESP 512 MiB и `/dev/vdb4` ANOS 11.5 GiB; PIN
   1234567890 дважды; установка завершена.
4. `parted`: p1/p2 на прежних секторах и с прежними метками; p3=8388608..9437183
   fat32 ANOS_ESP (boot,esp), p4=9437184..33554398 ext4 ANOS.
5. В ANOS ESP: `ANOS/vmlinuz`, `ANOS/initrd.img`, `EFI/ANOS/BOOTX64.EFI`,
   `EFI/BOOT/BOOTX64.EFI`, `loader/entries/anos.conf`.
   В carrier: слот `6d063ee1…`, `boot.cfg`, `session-vault/`.
   UEFI: «ANOS first».
6. Target загружен отдельно (без installer): English PIN-гейт v105 → PIN →
   AI Shell.

Скриншоты: [подтверждение](v105-free-space-confirm.png),
[завершение](v105-free-space-complete.png),
[PIN-гейт](v105-free-space-pin.png), [AI Shell](v105-free-space-shell.png).

Найденный в QEMU баг: `parted mkpart "ANOS ESP"` разбирает пробел как
следующий токен (invalid token: ESP). Имя раздела исправлено на `ANOS_ESP`
коммитом `06a7860`.

## Тесты

`tests/scenarios/test_installer_disk_tools.py`: парсер parted-free,
выравнивание, отказ <11 GiB, обнаружение md-массива. Полный discovery:
45 Python; Node 41.

## Подтверждение S5 (25.12)

S5 обновлена с v104 на v105 через `anos-update` (дельта v104→v105), после PIN
слот подтверждён: `activeVersion: 105`, candidate null,
`Confirmed ANOS firmware 6d063ee1…`.
