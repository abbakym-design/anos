# v84 — выбор файла с любой USB; меню ANOS/Windows; чистка дублей ANOS

Владелец подтвердил: **v83 загрузился на реальном Aspire S5** (после выбора
ANOS в F12).  v84 — следующие улучшения.

## USB без имени ANOSVPN

- удалены `/etc/udev/rules.d/85-anos-vpn-usb.rules` и
  `/etc/systemd/system/run-anos-import.mount` из root (и из image/);
- `usb_broker.py`: убран special-case ANOSVPN — все vfat/exfat/ntfs usb
  разделы монтируются как обычные read-only `/run/anos-usb/vol-*`;
- `setup.cjs`: больше нет путей `/run/anos/import/hiddify.txt` и
  `/run/anos/import/opencode.txt`; `readUsbFile(path)` читает выбранный
  пользователем файл (O_NOFOLLOW, лимит размера);
- `main.cjs`: кнопки «Импорт с USB» / «Импорт ключа с USB» открывают
  Electron `dialog.showOpenDialog` (defaultPath — первый USB volume /
  `/run/anos-usb`); выбранный путь проверяется realpath внутри
  `/run/anos-usb/`; отмена возвращает {canceled:true};
- renderer корректно обрабатывает отмену; тексты index.html обновлены:
  любая флешка, любое имя файла, выбор пользователем.

## Меню при старте (Windows / ANOS)

- `write_loader`: loader.conf теперь `default anos`, `timeout 5`,
  `auto-entries yes`;
- install(): после записи loader'а ищет Windows Boot Manager на старом vfat
  ESP (на md126 — p2) и копирует `/EFI/Microsoft` на наш ANOSESP (p8).
  systemd-boot увидит `EFI/Microsoft/Boot/bootmgfw.efi` и автоматически
  добавит пункт «Windows Boot Manager». Если не найден — будет только ANOS;
- при успешном efibootmgr --create: удаляются старые дубликаты `ANOS`
  (оставляется последний), затем BootOrder с ANOS первым.

v84: gen ec168318e6a96bc8ab8996bba16c819abbb72336051fce7fe1a3f749005130de,
root 2b2443b355489f21edf6d5764f504ee256d4c11f0d2f0c3e78496b4512f9e4f8,
installer sha 321ea084821c62f7ebccff2632801656c9c964b2e18c4e508062d4b19aa404a6.
Node tests 35/35. На реальном S5 v84 ещё не проверен (нужна переустановка
АНOС-раздела 7: D/E не нужны; PIN/state ANOS сбросятся, Windows не трогается).
