# v102 — исправления аудита 24.12 (P0 + часть P1/P2)

- Применён installer.patch: menu_item() с диапазоном 1..N во всех меню;
  у режима установки больше нет значения по умолчанию; docs/README исправлены.
- `anos-update` теперь отменяет установку, если снимок state не создан; команда
  вынесена в `_state_snapshot`, тест изолирован.
- CI и update_gate запускают полный `unittest discover -s tests/scenarios`
  (pypdf установлен; Node 41, Python 37).
- docs/UPDATES: zstd full-root fallback с v100; v99 — one-off полный источник.
- v102: smoke 51549940084, gate PASS, canary→stable, manifest
  fda537f3…, delta v101→v102 и root.ext4.zst.
- Автохук установщика после stable сначала был пропущен (sgdisk вне PATH);
  исправлено отдельным коммитом 57411a8, затем installer v102 собран и
  опубликован в rolling `anos-installer` (936 МБ) вручную тем же скриптом.
  Следующий stable проверит автохук штатно.
- Остались открыты: привязка smoke/gate к фактическому пакету (а не к
  пересборке v92 из исходников) и безопасная публикация через versioned staging.
