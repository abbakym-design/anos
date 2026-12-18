# v68: systemd-boot one-shot ID = anos-candidate.conf

Найдено в QEMU: `LoaderEntryOneShot` со значением `anos-candidate` без
суффикса `.conf` systemd-boot игнорирует — после reboot грузился default
active. Вручную `bootctl set-oneshot anos-candidate.conf` сработал, кандидат
загрузился (cmdline 0c4fcc…).
В v68 `systemd_boot_sync` теперь пишет `set-oneshot anos-candidate.conf`.
Unit-тест обновлён (4/4 OK).
Сборка: gen f11ad5dc8cc87089393795dc8b4d258eb61e3ef105fc056e92cf816c549a6d02,
root effe4b1bafa9cfeee95e0d07051ef8de43eeb6b598bdfc6e237a275a17a23746.

Попытка переустановить v68 на тот же target 12GB в QEMU не дошла до меню:
BootOrder с ANOS (поставленный прошлым install) всё ещё указывает на этот
target, поэтому OVMF загрузил старый target (v65 с init=/bin/sh) вместо
installer-образа. Нужно: новый чистый target, либо сбросить BootOrder/NvVars,
либо выбрать installer через UEFI boot menu. После этого — полный
повторный цикл v68: install → arm v69 → confirm → rollback.

Дополнение: первая попытка подменить ESP v68 упала с PermissionError (запись
в /Volumes была без разрешения) — из-за этого был чёрный экран (v64 ESP +
v68 carrier). Позже ESP v68 записан успешно. Но всё равно при запуске
installer-образа + target: сначала BootOrder ANOS грузил старый target v65
(init=/bin/sh, чёрный экран 800×600); после переименования NvVars на target
(скрыт .bak2) всё равно по serial видно загрузку v65 (cmdline generation
0c4fcc…) — OVMF продолжает выбирать старый target. Для переустановки нужен
новый чистый target либо UEFI boot menu/явный выбор installer-образа.

Итог: v68 (фикс .conf) готов и проверен unit-тестами; полный QEMU-цикл v68
ещё не выполнен. Предыдущий полный confirm/rollback-цикл остаётся в силе
на v64–v66 (там one-shot ставился вручную с .conf).
