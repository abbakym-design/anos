# v85 — BootOrder/дубликаты не менялись: неверные长 опции efibootmgr

На S5 после v84: без F12 загружается Windows, в F12 4×ANOS и 2×Windows
Boot Manager, при выборе ANOS в F12 появляется systemd-boot menu с ANOS
и Windows (меню и копия EFI/Microsoft работают).

Причина: efibootmgr 18 (Debian) **не принимает** длинные `--bootorder` и
`--delete` — их нет в help (проверено strings бинарника из root).
Правильные: `-o XXXX,YYYY` и `-b XXXX -B`.
v85 меняет вызовы на них. Теперь после установки:
- остаётся новая ANOS entry,
- `BootOrder` = ANOS первым → systemd-boot menu (с Windows) откроется
  автоматически при старте, без F12.

Про 2× Windows Boot Manager: наш код Windows entries не создаёт. Нужно
посмотреть `bcdedit /enum firmware` (или efibootmgr -v) — вероятно, часть
из них указывает на разные ESP/пути. Автоматически удалять старые Windows
entry без просмотра небезопасно; разберём отдельно.

USB-наблюдение: обычная панель «Флешка · файлов N · Показать» показывает
только разрешённые документы (.jpg/.jpeg/.pdf/.mp4) — txt там не виден by
design. Для VPN/ключа — кнопка «Импорт с USB»: новый диалог стартует в
`/run/anos-usb/vol-…` и показывает все файлы (v84). if dialog пуст — проверить
ФС флешки: usb_broker поддерживает vfat/exfat/ntfs.

v85: gen 4c157b8c4f1fd865a084a9f26597ea5e79463fef2c77bddd0a67757f9c65da31,
root 281cf4e72b25217c2d83a78d77b80198e6ad6f19a86869f5b772e36974a3c058,
installer sha c4b014f4738abc25ef0d3b74bfb24661d3ebff82a3f7cd3d7d5030954ae3d797.
