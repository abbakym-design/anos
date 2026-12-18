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
