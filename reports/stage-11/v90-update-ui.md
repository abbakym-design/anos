# v90 — встроенный UI обновления ANOS (20.12.2026)

- В «Первом запуске» блок «Обновление ANOS»: строка «Установлена ANOS vN»,
  статус lastCheck, кнопки «Проверить обновления», «Установить vN»,
  «Перезагрузить». main.cjs: IPC update:status/check/install/reboot; вызовы
  идут через `/usr/local/bin/anos-root` → `/opt/anos/bin/anos-update.py`
  (status/check/install; reboot → systemctl reboot --no-block).
- `/etc/anos/update.json` в корне v90 = GitHub URL
  https://github.com/abbakym-design/anos/releases/download/anos-updates
  (также добавлен в image/build-kiosk.sh).
- v90: manifest 90, root cebb3a86…, gen ba6f6744…; ассеты GitHub release
  anos-updates заменены (check на v89 → доступно v90). Дельта от v89.
- Проверка tests/scenarios: 35/35 (в мок chat-entry добавлены методы
  update* new preload API). Внимание: UI-блок ещё не проверен на S5 —
  v90 кандидат установлен, ждём PIN/confirm. Для rollback-теста: после
  reboot кандидат v90 → PIN-гейт, PIN не вводить → power cycle → должен
  вернуться v89; затем повторить install v90, PIN, confirm.
