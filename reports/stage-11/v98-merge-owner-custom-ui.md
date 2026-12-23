# v98 — слияние доработок владельца из state-слоя с v96

На S5 `/opt` — overlay, а в state-upper лежали 8 файлов `anos/apps/ai-shell`,
изменённых владельцем (v94-эра): index.html, main.cjs, preload.cjs,
provider.cjs, renderer.js, style.css, workbench-renderer.js, workbench.cjs.
Они перекрывали v95/v96, поэтому основной UI оставался русским; vault-gate
в state-слое отсутствовал, поэтому PIN-гейт был новым.

Сделано:
- Архив state-upper получен с S5 (39 403 B), распакован и сверен с v94.
  Изменения: fullscreen-кнопка + Esc/Ctrl+Shift+W, полоса прогресса
  запроса, чтение .txt на Верстаке, расширенный каталог моделей.
- Трёхсторонний merge (v94 → v96 + state) восьми файлов прошёл без
  конфликтов. Добавлены английские переводы новых подписей и динамических
  атрибутов fullscreen (translateUiText).
- build-v98 основан на v96 root (v97 autoheal НЕ включается), явно пишет все
  8 merged-файлов. manifest 9c3dc93f….
- В vault-gate (его нет в state-overlay) добавлен обход: до unlock снять
  snapshot новых 8 файлов в /run/anos-kiosk/ui-v98; после успешного unlock,
  если /opt/anos/apps/ai-shell/index.html всё ещё без ui-language, через
  anos-root скопировать snapshot поверх stale-файлов state-overlay.
- После этого новый main window получает merged v98. Владельцу: установить v98,
  PIN, проверить English UI, Interface language, встроенный USB-импорт.

Следующий шаг после подтверждения: проверить выбор языка/импорт VPN на S5
и закрыть этап.

## Выпуск

- Smoke 51289114216 (HEAD 8ddda4f2) success; gate PASS canary+stable.
- canary и stable опубликованы, стабильный manifest 9c3dc93f…, все 5 ассетов 201.
- Ожидает S5: установить v98, PIN. vault-gate после unlock перезапишет
  state-overlay ui файлами v98; English UI + Interface language + встроенный
  USB-выбор должны появиться в этом же запуске.

## Подтверждение S5 (23.12.2026)

Владелец после установки v98: «Все заработало!» — новый English UI
загрузился, state-overlay ai-shell заменён объединёнными файлами v98,
выбор языка и встроенный USB-импорт доступны. Цель этапа подтверждена на S5.
