# Обязательный gate и canary/stable (21.12.2026)

- `lab/update_gate.py VERSION --channel canary|stable`: production-signature
  verify, manifest version, Node-сценарии, compileall, три Python-теста
  обновления, последний успешный self-hosted `anos-update-smoke` workflow
  на текущем HEAD (для stable — manifest canary == candidate).
- `lab/publish-update-github.sh` по умолчанию `ANOS_CHANNEL=canary`;
  stable — явно `ANOS_CHANNEL=stable`.  Без gate скрипт не начинает upload.
- Каналы: `anos-updates-canary` и `anos-updates`; тот же набор ассетов
  manifest/sig/vmlinuz/initrd/delta.  Stable URL по-прежнему прописан в
  образе; canary подключается заменой URL в `/etc/anos/update.json`.
- Проверка: smoke на HEAD 80a0813 — run 50781704974 success.
  `GATE PASS v91 canary/stable`, затем production v91 опубликован в canary
  (создан release) и повторно в stable; manifest обеих ссылок совпадает
  (sha 12e7e087…).
- production private key на VDS не был; gate запускался на Mac.
