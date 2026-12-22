# v94 — подтверждение по local UI-ready, английский PIN-гейт (22.12.2026)

- `apps/ai-shell/renderer.js` при показе чата (после PIN) шлёт
  `reportStartup({kind:'ui-ready'})` через два кадра. `startup-metrics.cjs`
  пишет `/run/anos-kiosk/ui-ready.json` (mainStartBootSeconds,
  uiReadyBootSeconds, automatic). `chat-ready.json` остаётся для метрик.
- `anos-slot-confirm.path`, `firmware-package confirm-ready` и
  `anos-clean-smoke.service` используют ui-ready; доступность OpenCode/VPN
  на confirm больше не влияет. Проверка соединения — отдельно.
- PIN-гейт: `vault-gate.html/js` теперь English, только PIN (вход/создание)
  и «Forgot PIN?» → reset with `DELETE VAULT`; сетевые настройки и журнал
  загрузки убраны. Сообщения `anos-vault.py` и `vault-gate.cjs` переведены.
- Ошибка, найденная smoke-прогоном: build-v94 не копировал vault-gate,
  startup-metrics, unit и anos-vault (и lab/ci/build-v92-ci.sh тоже).
  Файлы добавлены; production root пересобран (manifest 0a6323c8…).
- Smoke на HEAD bcb0e79 — run 51087675281 success (confirm+rollback),
  gate PASS canary и stable, v94 опубликован canary→stable (manifest
  0a6323c8…). Тесты: 38 Node + Python OK.
