# 1. Удаление «Пробной вкладки» (тестового каталога) — 18.12.2026

Удалено полностью из приложения и production-сборки:
- `apps/ai-shell/index.html` — кнопка `catalog` «Пробная вкладка»;
- `apps/ai-shell/renderer.js` — `showCatalog`, `with-catalog` (переименован в `with-split`), ветки layout;
- `apps/ai-shell/preload.cjs` — `showCatalog` API;
- `apps/ai-shell/main.cjs` — отдельный WebContentsView/сессия/фикстура каталога,
  `setup:catalog`, `browser` control, `catalogReady`, каталог-зависимые smoke-ветки;
- `apps/ai-shell/browser.cjs` — удалён;
- `services/mcp/browser/server.py` — удалены инструменты `catalog`/`select`;
  остались только YouTube-инструменты (stage3);
- `apps/ai-shell/opencode-output.cjs` — счётчики инструментов теперь
  `{ total, failed }` вместо конкретных catalog-имён;
- удалены `tests/fixtures/catalog.html`, `catalog.js`, `tests/scenarios/browser-control.test.cjs`;
- `image/build-kiosk.sh` — не копирует фикстуры каталога;
- добавлен тест-страж `tests/scenarios/no-test-catalog.test.cjs`.

Не тронуто: «Холст», «Расход», YouTube-инструменты.
`--smoke` теперь проверяет загрузку окна и отсутствие вкладки; `--agent-smoke`
отправляет простой текстовый запрос (без каталога).

Проверка: `node --test tests/scenarios/*.test.cjs` → **35/35 pass**
(было 36: −3 теста каталога, +2 новых теста-стража).
