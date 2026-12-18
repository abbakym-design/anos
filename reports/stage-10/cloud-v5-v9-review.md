# Новые облачные изменения v5–v9 — листинг и решение (18.12.2026)

Источник: облачный WebDAV `/anos-config` (снимки `state-0005…0009`).
Локальный WebDAV Acer (`http://192.168.50.55:8080`) после PIN: только `README.txt`.
Итого накопительно v4 → v9: 8 файлов `apps/ai-shell` + `anos-audio.service`,
плюс рантайм-шум NetworkManager.

## Версии

| Версия | Время | Размер | Дельта |
|---|---|---|---|
| 5 | 09:46:32 | 27 997 | 4 файла ai-shell: main.cjs, preload.cjs, renderer.js, web-tabs.cjs; −printer.json; NM leases |
| 6 | 10:02:26 | 32 517 | canvas.cjs, style.css, vault-gate.css — светлая тема |
| 7 | 10:13:17 | 32 901 | + anos-audio.service и want-ссылка |
| 8 | 10:22:15 | 37 374 | index.html; main/preload/renderer/style/web-tabs — навигация вкладок (← → ⟳) |
| 9 | 10:28:39 | 37 401 | renderer.js — запоминать ответ, пришедший потоком (else-ветка) |

## Что именно добавлено (накопительно)

**Персистентность (v5, v8, v9)** — новые файлы в vault:
- `chat.json` — история чата (до 200 сообщений), `chat:load/chat:save` IPC;
- `dialogue.json` — последние 4 пары реплик для контекста;
- `ui.json` — ширина чата (chatPercent);
- `web-tabs.json` — открытые вкладки (url/label/youtube) и активная;
- `restoreSavedTabs()` — восстановление до 5 вкладок при старте (не блокирует запуск).

**Навигация web-вкладок (v5, v8)**:
- `web-tabs.cjs`: `goBack/goForward/reload`, `navigationState()`, `snapshot()`, `did-navigate-in-page`;
- `main.cjs`: IPC `tabs:back|forward|reload|navstate`;
- `preload.cjs` и `renderer.js`: кнопки ← → ⟳, обновление состояния;
- `index.html`: контейнер `web-nav`.

**Светлая тема (v6)**: `style.css` (полная палитра), `vault-gate.css`, `canvas.cjs` (слепой ввод).

**Звук (v7)**: `anos-audio.service` → `amixer -c PCH sset Master 100% unmute`
(After=sound.target, Before=anos-kiosk.service).

**Мелкое (v5/9)**: устойчивость: при потоковом ответе текст сохраняется в chat.json.

## Проверка

Временная подстановка файлов v9 в `apps/ai-shell` → `node --test tests/scenarios/*.test.cjs`:
**32 pass / 4 fail**. Все 4 — `tests/scenarios/chat-entry.test.cjs`:
`window.shell.loadChat is not a function` — тестовые заглушки не знают новых
`loadChat/saveChat`. Это правится добавлением заглушек в тест (не в продукт).

## Предлагаемое решение

**Принять** набор v5–v9 как один кумулятивный set (8 файлов ai-shell + audio unit,
после починки 4 тестовых заглушек). **Не переносить** в систему рантайм-мусор:
NetworkManager leases, seen-bssids, timestamps, random-seed, systemd tmp-каталоги.
`printer.json` исчез в v5 потому, что это следствие отката на v3 — принтер надо
настроить заново через чат (не блокер).


## Решение (18.12.2026)

Принято: кумулятивный набор v5–v9 (8 файлов ai-shell + anos-audio.service).
- Файлы v9 перенесены в `apps/ai-shell/`.
- `anos-audio.service` сохранён в `image/anos-audio.service` и добавлен в
  `image/build-kiosk.sh` (+multi-user.target.wants).
- Тестовые заглушки `tests/scenarios/chat-entry.test.cjs`: добавлены
  `loadChat: async () => []`, `saveChat: async () => {}` → тесты **36/36**.
- Рантайм-шум (NetworkManager leases, seen-bssids, timestamps, random-seed)
  в систему/репозиторий не переносится.
