# v56: generic kiosk unit (без Acer DRM by-path) — 18.12.2026

Диагноз бывшего «kiosk не стартует» в QEMU: `anos-kiosk.service` имел
Acer-специфичные строки
`ExecStartPre=/usr/bin/ln -sfn /dev/dri/by-path/pci-0000:00:02.0-card …` и
`timeout 15 until test -e /run/anos-kiosk/drm-card` → в QEMU путь отсутствует,
`timeout` возвращал 124 → `anos-kiosk.service: exit-code status=124` в цикле.
Это не регрессия v55, а Acer-специфичный юнит.

v56 (из v55): `image/anos-kiosk-generic.service` — тот же юнит без трёх
DRM-строк (универсальный DRM выбор cage). Сборка: gen
`aee9e3f505bdc3844810eca0320726b48e96916083d052ff32715676917c2907`,
root `5a9e5f1bb611f0560bba3354d7048c2063f5ca048cace859f9d83c75cf60c2cc`.

QEMU v56 с carrier (session-vault без vault.luks): в логе vault.socket/
anos-vault — `ConnectionResetError`/`service-start-limit-hit` при вызове
`request_lock`; kiosk dependency fail. Это состояние «нового» Сейфа (не
авторизованный путь). Проверить на установленной цели с созданным vault
(после инсталлятора) — ещё предстоит.

Важно: v56 пока не является образом для установщика — это ветка для
тестирования универсального kiosk-юнита; устанавливаемый v55 root сохраняет
Acer-specific DRM строки (для теста установщика на QEMU нужно ставить v56).

## Итог: установка v56 → PIN-гейт → PIN → AI Shell

- Установка установщиком v56 на тот же MBR-раздел (6 ГиБ): выбор `/dev/vdb1`,
  PIN 1234567890, пустой ключ → vault, Installation complete.
- Перезагрузка (direct kernel, carrier UUID f1723f50…): появился **экран
  «Сейф сессий» с PIN** (скриншот v56-installed-pin-gate-qemu.png) — kiosk
  работает после универсального юнита; exit-124 ушёл.
- Ввод PIN 1234567890 → гейт открыт → экран «Первый запуск» AI Shell
  (сеть не настроена — QEMU без NIC; бесплатная модель).
  Скриншот: v56-installed-firstrun-qemu.png.
- Значит: установщик создаёт рабочий vault с PIN, установленная система
  загружается и принимает PIN. Осталось: ESP/efibootmgr, UEFI/systemd-boot,
  сеть/ключ, сохранение provider key (в этом прогоне ключ был пустой).
