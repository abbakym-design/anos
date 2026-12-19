# v76 — диагностика в файл на ESP установочной флешки

Причина: на Aspire S5 не работает Shift+PageUp (нет scrollback), экран гаснет
и рябит; длинную диагностику v75 нельзя снять с экрана. В v76 она собирается
в файл **`ANOS-DIAG.TXT`** в корне FAT ESP установочной флешки (виден на Mac)
и выводится короткое подтверждение `Diagnostics saved to USB ESP: /dev/… →
ANOS-DIAG.TXT`.

В лог пишутся: cmdline, `lsblk -a -b`, /proc/mdstat, /proc/partitions, /dev/md*,
/sys/block, `mdadm --assemble --scan --run --verbose`, `mdadm --detail-platform`,
`mdadm --detail --scan`, `mdadm --detail /dev/md/imsm0`/md127/md126 (если есть),
`mdadm --examine /dev/sda|sdb`, последние 500 строк dmesg. Запись идёт в ESP
того же диска, с которого смонтирован `/run/anos-firmware` (ищется по lsblk
рядом с carrier-разделом). В loader-запись v76 добавлен `consoleblank=0`,
чтобы экран не гас.

Проверено в QEMU: загрузка v76 без целевого диска → сообщение
`Diagnostics saved to USB ESP: /dev/vda1 → ANOS-DIAG.TXT`, файл 42 496 байт
реально появился на ESP (после проверки удалён из образа; sha восстановлен).
Реальный IMSM-массив по-прежнему требует теста -> после v76 забрать ANOS-DIAG.TXT.

v76: gen 2729adb1ce27ebe9234ebcc27ab7f0ad91010c01d4a250b128a9aafac86d29a3,
root 577c3d0bbe312680430d7d3331ad749e4d18bdfc5a2acdb8f818aa7eb06943be,
installer sha 431... → **f38a4b9f2492d38e4435c1ca417f1246c226f73aef5f54d808d1e21499d1f420**.
