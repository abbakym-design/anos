# v96 — сброс кэша Electron при старте (после v95 остался старый UI)

Факты после v95: PIN-гейт новый (английский), но основное окно осталось
старым: русские подписи, нет i18n, «Импорт с USB» открывает системный
диалог. В `root.ext4` v95 новые файлы есть, в QEMU v95 UI английский.
Вероятная причина: постоянный vault-профиль Electron (`sessionData` в
`ANOS_VAULT_DATA/electron`) содержит V8 code cache; main window может
использовать старый renderer, тогда как vault-gate использует временный
профиль и потому новый.

- В `main.cjs` перед `win.loadFile(...)` добавлено:
  `await win.webContents.session.clearCodeCaches({})` и `clearCache()`.
  Это заставляет новый generation исполнять свои файлы из root.
- v96 production manifest 28f0097c….
- Требуется: smoke, gate, canary→stable и проверка на S5 (English UI,
  выбор языка, встроенный USB-список).

## Выпуск

- Smoke run 51276138561 (HEAD f553fbd2) — success; gate PASS canary и stable.
- canary v96 опубликован. Первая stable-попытка оборвалась таймаутом GitHub
  upload после manifest/sig; повторный `publish-update-github.sh 96` прошёл
  полностью (все 5 ассетов 201, manifest served 200).
- Ожидает проверки на S5: после установки v96 основной UI должен стать
  English, появится «Interface language», а «Импорт с USB» — внутренний
  список файлов.
