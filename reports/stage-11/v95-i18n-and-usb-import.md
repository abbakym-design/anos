# v95 — i18n + импорт с USB через встроенный список (в работе, 23.12.2026)

- Системный язык: `/run/anos-firmware/ANOS/language.json` на carrier,
  default `en`; `anos-vault` (root) читает/пишет через действия
  `language` / `set-language`; PIN-гейт получает язык через vault IPC.
  main → `i18n:get` / `i18n:set`; селектор `#ui-language` в настройках;
  переключение → reload окна. `locales/en.json` (363 строки) и
  `locales/ru.json`; новые языки — файлами locалей (docs/LOCALIZATION.md).
- Renderer переводит статичный DOM и динамические textContent;Transcript
  чата исключён из перевода. PIN-гейт также переводится (en/ru).
- USB-импорт VPN/ключа: вместо системного dialog — `<dialog>` со списком
  файлов из USB-инвентаризации; IPC `setup:import-vpn-usb` /
  `setup:import-provider-usb`, чтение через `usbRead`; явные ошибки.
- Сборка v95: manifest 3b4efa6b…; build-v95 + lab/ci/build-v92-ci.sh
  включают locales и vault-preload.
- Требуется: smoke workflow, gate, canary→stable, установка v95 на S5,
  проверить переключение языка и импорт VPN/ключа с флешки.

## Выпуск

- QEMU smoke run 51266199668 (HEAD b9c1d44) — success.
- Gate PASS canary + stable; v95 published in `anos-updates-canary` and
  `anos-updates`. Manifest sha 3b4efa6b….
- Осталось проверить на S5: установка v95; селектор Interface language
  (default English → Russian); импорт VPN и OpenCode-ключа с USB через
  новый список. После проверки закрыть цель.

## QEMU visual check v95

- confirm-after-pin screenshot v95: default interface is English —
  Workbench / Journal / Connection, "AI Shell" hints, Send/Stop/Canvas/Usage,
  English update/pin strings; default language file is absent → en.
- S5 после выпуска пока не в сети (ping fail); ожидаем установку v95.

## QEMU visual check языка ru

- На тестовом candidate v95 (новая PIN-страница без сети/логов) с
  `/ANOS/language.json` = `{"language":"ru"}` PIN-гейт отображается
  по-русски: «Сейф сессий», «Введите PIN…», «Открыть Сейф», «Забыли PIN?».
- Значит выбор языка доступен до разблокировки и работает на новом gate.
