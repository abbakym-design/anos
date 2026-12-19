# v73 — «Disk tools» в установщике: сжать NTFS и создать раздел без Windows

Причина: на Aspire S5 один `C:` (103 ГБ, свободно 40+ ГБ) + разделы
восстановления; в «Управлении дисками» пользователь не смог создать
раздел. Добавлен пункт **D** в меню выбора раздела установщика.

Что добавлено в образ:
- `parted 3.6`, `libparted2t64 3.6`, `ntfsresize/ntfs-3g 2022.10.3`,
  `libntfs-3g89t64`, `dmidecode 3.6`, `partprobe`, `ntfsfix`, `partx`,
  `libfuse3-4` (из Debian trixie main; .deb распакованы в root v73).
- `image/anos-installer.py`: `disk_tools()` — интерактивный сценарий:
  1) выбираешь NTFS-раздел (C:), 2) сколько GiB освободить (по умолчанию
  12), 3) `ntfsresize --info` показывает минимальный размер, 4) подтверждение
  `SHRINK`, 5) `ntfsresize --no-action` (preflight) → `ntfsresize --size`,
  6) `parted -s … unit s resizepart`, 7) `parted -s … mkpart ANOS ext4`,
  8) `partprobe` / `partx -u`, возврат в список разделов.
- Выравнивание начала нового раздела — 1 MiB; вычитается ровно запрошенный
  объём (возможно +<1MiB за счёт выравнивания).
- `shrink_plan()` покрыт unit-тестом `test_installer_disk_tools.py` (3 теста,
  добавлен в CI).

Проверено в QEMU init-shell v73 (kernel+initrd direct, carrier v73):
`parted --version` → 3.6, `ntfsresize --version` → v2022.10.3,
`dmidecode --version` → 3.6 (все библиотеки на месте). Unit-тесты 3/3.
**Не проверено**: реальный NTFS-раздел (нет NTFS в QEMU-стенде). Первый
запуск — на Aspire S5; при ошибке — остановиться, не подтверждать установку.

Версия 73: gen 5195fa3da0012cb6f999b75d9ee083f5974643b63ae7a0df2e73b0a68784cbc7,
root 27c8985a336d27e681f8320626eeeeb7872ea0ec687a0e112483e1fd3af218c8.
Образ: image/out/anos-installer-v73.img (sha256 рядом).
