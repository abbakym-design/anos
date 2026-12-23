# v97 — автоочистка старого UI из state-overlay (23.12.2026)

Диагностика на S5: `grep -c ui-language /opt/anos/apps/ai-shell/index.html` = 0,
новые locales видны, `/opt` — overlay. Значит, state upper содержит старые
файлы ai-shell (v94-эры), перекрывающие v95/v96; PIN-гейт не перекрыт.

- Новый path-unit `anos-fix-ui-shadow.path` (PathExists=/run/anos-vault/session/data)
  запускает oneshot `anos-fix-ui-shadow.service` после разблокировки.
- `/opt/anos/bin/anos-fix-ui-shadow.sh` ждёт строку overlay `upperdir=.../layers/opt/upper`
  в mountinfo; если `upper/anos/apps/ai-shell/index.html` не содержит
  `ui-language`, переносит всю папку в `/run/anos-firmware/ANOS/ai-shell-stale-<ts>`
  и делает `systemctl --no-block restart anos-kiosk.service` (потребуется ещё раз PIN).
- Файлы добавляются в build-v97 (service/path/script + symlink в multi-user.wants).
- Ожидается: установка v97 → после PIN возможен однократный перезапуск kiosk →
  повторный PIN → ENGLISH UI и блок Interface language.
