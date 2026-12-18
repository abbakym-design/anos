# Механизм обновления базового образа — реализация (18.12.2026)

Состав:
- `image/anos-update.py` (+ symlink `/usr/local/bin/anos-update`);
- `image/anos-update-check.service` + `.timer` (OnBootSec=2min, OnUnitActiveSec=6h);
- установка в `image/build-kiosk.sh`; в промпт оператора добавлены команды;
- `image/anos-vault.py` — после unlock state_apply запускает `anos-update check --quiet`
  (timeout 25 с, результат в journal `anos-vault: update-check: ...`);
- настройка источника — `/etc/anos/update.json` (`{"url": "...", "user": "...", "password": "..."}`
  или публичный HTTPS-каталог). Нет файла — check тихо «не настроен».

Команды: `anos-update status` (JSON active/activeVersion/candidate/lastCheck),
`anos-update check [--quiet] [--source URL|DIR]`, `anos-update install [--source …]`,
`anos-update cancel`.

Логика install: скачать `manifest.json` + `manifest.sig`, проверить Ed25519
(openssl pkeyutl с `/etc/anos/firmware-release.pem`), сравнить version с active;
скачать vmlinuz/initrd.img и root.delta.gz (или root.ext4), вызвать
`firmware-package arm-delta …`; сказать «перезагрузите и введите PIN».
Подтверждение/откат — штатный A/B `anos-slot-confirm`.

## Проверка (macOS, фиктивный носитель /tmp/updfake = v53)

- `check --source v54` → «Доступно обновление ANOS: v54 (установлено v53)»;
- `check --source v53` → «ANOS: обновлений нет (v53)»;
- подменённый manifest → «подпись manifest недействительна — отклонено», rc 1;
- `install --source <v54 delta>` → candidate `96c54be9…` (v54), boot.cfg:
  active=`a4b5b172…`, candidate=`96c54be9…`, vmlinuz/initrd/root.delta
  проверены и развёрнуты `firmware-package arm-delta`.
  (На macOS grub-editenv заменялся stub'ом; в образе — настоящий.)

Ещё НЕ развёрнуто на Acer (нужен новый образ/патч). Тесты JS: 35/35.
