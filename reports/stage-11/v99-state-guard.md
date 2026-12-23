# v99 — защита state-слоя при обновлении

Проблема: state-upper (`/opt/...`) перекрывает новые файлы корня; v98 закрыл
этот случай разово (слияние + vault-gate). Для будущих обновлений нужен
общий механизм.

## Поведение по умолчанию (полный автомат)

- Перед установкой обновления `anos-update install` автоматически делает
  `anos-state snapshot pre-update-vN-<время>` (весь state).
- После первого unlock кандидата `anos-vault.state_apply` вызывает
  `/opt/anos/bin/anos-state-guard.py`. Он сравнивает файлы оболочки с
  pre-unlock снимком нового root (`/run/anos-kiosk/ui-root`, делает vault-gate).
- Если пользовательская версия отличается: сохраняет её в
  `/run/anos-firmware/ANOS/customizations/<from>-to-<to>-<time>/ai-shell/`,
  пишет `latest.json`, затем применяет новые файлы. Т.е. обновление
  продолжается автоматически, настройки/кастомизации не теряются.
- Обычные пользовательские данные вне конфликтующих файлов не затрагиваются.

## Расширенные настройки

В «Первом запуске» появился блок «Расширенные настройки»:
- чекбокс «Сохранять мои изменённые файлы при обновлении (кастомизация)»
  (по умолчанию выключен; включённый — guard оставляет state-версию);
- «Восстановить мою версию» — возвращает сохранённые файлы и включает
  кастомизацию; требуется перезагрузка;
- summary: версия файлов и список.

Vault-control API: `state-guard-status`, `state-guard-policy`,
`state-guard-restore`; IPC/preload связи в main/preload; словарь en дополнен.

## Проверка

- Юнит-тест `tests/scenarios/test_state_guard.py` (включён в gate) — default
  backup+apply, preserve mode и no-candidate.
- v99 smoke и release expected.
