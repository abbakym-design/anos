# Этап 10 · ANOS Operator — статус 17.12.2026 (вечер)

18.12: тест скорости — один и тот же запрос (Rossko login) на Acer и в DSH-сессии дал одинаковое время (набл. владельца); железо исключено — `speed-comparison-2026-12-18.md`.

Цель этапа и критерии готовности к «кожаному» испытанию: `goal-and-dor.md`; протокол — `human-trial-protocol.md`;
лист наблюдателя — `human-trial-observation.md`; шаг владельца — `owner-clean-boot.md`.

**19:45 владелец ввёл PIN на v53.** Снаружи (Mac): TCP 22 закрыт, TCP 9222 закрыт, ping отвечает; SSH Acer недоступен — это ожидаемый чистый образ.
После PIN проверено с Mac: WebDAV на `http://192.168.50.55:8080/` → PROPFIND **207**, GET README **200** (через прокси curl даёт пустой ответ — probe без прокси работает).
Значит state-слой применился после PIN и v53 чистый образ работает.

**20:37 владелец прислал фото AI Shell** (`reports/stage-10/evidence/v53-active-IMG_9300.HEIC`): вывод
`# active=a4b5b1726ac5de6c005a792133229089bb231907d874b626355c5b9c72b58636` — **v53 подтверждён**, чат работает. **20:54 DoR-H ВЫПОЛНЕН.** Сухой прогон на чистом v53: 20:43 сценарий 1 (WebDAV) — PASS (dryrun.txt 200, PROPFIND 207); 20:44 сценарий 2 (принтер) — PASS (job-0047, 446 Б); 20:50 откат restore 3 — код 0 (фото), 20:54 после reboot+PIN: 22/9222 закрыты, 8080 OPEN, dryrun.txt → 404, README.txt → 200 — сценарий 3 PASS. Обновлён `dor-checklist.md`.

## Сейчас на Acer

- Активен **v53** `a4b5b172…` (чистый образ); подтверждён фотографией 20:37.
  В слотах — v52, v54 (чистый smoke), v53.
- **Root-оператор**: `anos-root 'команда'` из чата → uid=0(root) (v35).
- **State-слой**: overlayfs для `/etc`, `/usr`, `/var`, `/home`, `/opt` на
  носителе; монтируется после PIN (вызов из `anos-vault.py`), снимается перед
  lock; переживает перезагрузку. Снимки: `anos-state snapshot NAME`.
  Снимки: `v39-init`, `webdav-working`.
- **WebDAV-прототип** (сделан через чат): `anos-webdav.service` (rclone,
  0.0.0.0:8080, `/srv/webdav`, README.txt) — активен после reboot + PIN.
  PROPFIND 207, GET 200.
- Таймаут чат-задачи 15 мин (было 90 с, v40), steps 48. Авто-блокировка
  300 с откладывается, пока задача идёт (v41).
- v42: lock не падает, если remount carrier в ro даёт EBUSY; пишет warning
  в journal, Сейф блокируется, gate показывается. **Носитель остаётся rw.**
  Диагностика 17:29: s_remove_count=0; mnt_get_writers(id45)=1 после
  state apply; mnt_want/drop_write и *_file сбалансированы; дисбаланс
  mnt_get_write_access/put (33/6) — вероятная зона overlayfs. Не решено.
  **17:38 решение владельца: риск принят, EBUSY не чиним; v42-fallback
  остаётся, идём дальше (авто-reconcile облачного конфигуратора).**
- **v43–v44: постоянная сессия OpenCode** — `--session ses_anos_operator`,
  XDG/HOME и рабочий каталог в `ANOS_VAULT_DATA/opencode`. Проверено:
  после restart kiosk (история приложения очищена) агент помнит «каракатица».
- **v45: оркестратор** — субагент `researcher` (mode subagent); проверено
  через чат: task → дочерняя сессия → отчёт; ответ «Задачу выполнил субагент researcher».
- **v46–v47: облачный конфигуратор** — `anos-state restore NAME` +
  `anos-cloud-config push/list/pull/restore`; версия 1 в WebDAV-облаке,
  restore проверен (файл-маркер исчез). После restore (detach+apply)
  EBUSY-дефект v42 вернулся (idle lock 17:11: carrier stays rw).
- **v48: авто-reconcile** — после unlock state_apply вызывает
  `anos-cloud-config reconcile`: облачный manifest новее applied →
  pull+restore; иначе no-op. Проверено (1→2, offline-устойчиво).
- **v49: облако opt-in** — `cloud-config.json` (`enable/disable`), по умолчанию
  выключено (файла нет). Без enabled reconcile — тихий no-op, ошибок нет;
  ленивое чтение webdav.json; сообщения «облако не настроено/недоступно».
  Сейчас на Acer включено после теста.
- **v50: подпись manifest Ed25519** — ключ устройства в
  `session/data/cloud-keys/`; push подписывает manifest + .sig; reconcile/pull
  проверяют; неподписанный/подменённый отклоняется. Проверено.
- **v51–v52: принтер через чат** — `anos-printer` (IPP, конфиг в
  /etc/anos/printer.json), виртуальный IPP-стенд на Mac; чат-сценарий
  «настрой принтер + тестовая страница» → №44; после reboot config жив;
  v52 — обход HTTP_PROXY для LAN IPP/WebDAV.
- **v53–v54: чистый образ** — убран lab-SSH (unit/ключи/want), ssh masked;
  v54 = v53 + smoke-unit (авто-reboot 180с). Проверено: порт 22 закрыт
  226 с, затем fallback на v52; trial.env used. Кандидат отменён.
  Осталось: PIN-вход на чистом образе (владелец) и сухой прогон UI.
- **Откат через чат проверен (18:41)**: v4 → `anos-cloud-config restore 3`
  через чат → /etc/anos/printer.json исчез, v3 пережил reboot. Нюанс:
  applied остаётся 4 (restore его не обновляет), поэтому reconcile не
  возвращает v4; после проверки вернулись на v4 через `restore 4`.

Подробный протокол v35–v54 и хэши: `operator-v35-v54.md`.

## Восстановление после удаления ANOS (начало дня)

- `reports/stage-10/design.md` восстановлен из `888.txt.rtf`; состояние
  приложений приведено к v32 со слота Acer (тесты 36/36).
- v33: режим opencode.json 0600→0644; v34: `/etc/opencode/opencode.json`
  policies → `[]` (было deny-all → «Blocked by configuration policy»).
- Дальше — работа этого дня (v35–v41, выше).

## Что дальше по этапу 10

1. EBUSY remount-ro — риск принят владельцем 17:38 (v42-fallback остаётся;
   в отчётах фиксировать как accepted risk).
2. `anos-state restore` (откат из снимка) — сейчас только snapshot/list.
3. Ротация/отзыв ключа подписи manifest (сейчас ключ один, в Сейфе).
4. Облачный конфигуратор: manifest+снимок в WebDAV, reconcile, версии/откат.
5. PIN-вход владельца на v53 и сухой прогон DoR-H через UI.

## Осторожно

- `/run` после reboot теряется (lab-cdp drop-in, CDP-туннель) — включать заново.
- В v37 manifest version = 36 (сбой нумерации при пересборке); v38+ — правильно.
- state-detach не снимает вторичные mount'ы поверх слоёв (tmpfs /srv, bind
  /srv/webdav); проверено, что не мешает повторному apply.

18.12: разобраны новые облачные state v5–v9 (облачный WebDAV): принят кумулятивный набор (chat/tab persistence, навигация вкладок, светлая тема, audio unit); тесты 36/36 после починки заглушек. Детали: cloud-v5-v9-review.md.

18.12 (этап 11, п.1): «Пробная вкладка» удалена из кода/сборки, тесты 35/35. Подготовлен cloud-патч catalog-fix.tar.gz; нужен запуск через чат (anos-root) → push v10 → reboot+PIN.

18.12 (этап 11, п.3): реализован anos-update (check/install/cancel + таймер, автопроверка при unlock); проверено на фиктивном v53 → v54, подпись/отказ. См. reports/stage-11/update-mechanism.md. Не развёрнуто.

18.12: владелец уточнил — текущий Acer = Aspire 8951G (не тестовое), тестовое = Aspire S5. Попытка catalog-fix: tar скачан, но push не прошёл — apply.sh grep падал на строке smoke-проверки в main.cjs; исправлено, v55 пересобран, tar обновлён (sha 0a5095de…).
