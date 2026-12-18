# v59: English system locale по умолчанию

v59 = v58 + `/etc/locale.conf`:

```
# ANOS default: English system locale.
LANG=C.UTF-8
```

Попытка также переписать `/etc/vconsole.conf` отменена: в образе это
симлинк `default/keyboard`; `debugfs write` поверх него ломает inode
(e2fsck: incorrect filetype), поэтому существующий Debian-default раскладки
не трогаем.

Сборка: gen 384f034d6b7b61c1e72ec17555ee99aa46e860d65e4f4dfe7cfe415d282cdffc,
root 79cdc9631abc8a78a4d40f4312491d31b0770988c1b771876db4e43b7edaf687.

QEMU/OVMF: `ANOS installer — English wizard`, 3 раздела цели →
vdb3 → YES → PIN → пустой ключ → Installed slot 384f034d… →
UEFI boot entry files → NVRAM ANOS → vault → Installation complete.
Скриншоты: evidence/v59-uefi-installer-menu-qemu.png,
evidence/v59-uefi-installer-complete-qemu.png.
Файл locale.conf проверен на образе через debugfs.

Текущее состояние RU/EN: интерфейс AI Shell пока на русском; язык
распознавания голоса переключается (ru / auto / en), чат отвечает на языке
пользователя. Отдельного переключателя языка всего UI пока нет — это
остающийся пункт п.4.
