# Этап 10 · ANOS Operator — root, state-слой, WebDAV (17.12.2026, v35–v54)

Продолжение после восстановления (v33/v34, см. status.md). Всё проверено на Acer
(192.168.50.55), активная версия на конец работы — **v41**.

## Что сделано

### v35 — root-оператор

- `/opt/anos/bin/anos-root-broker.py` — Unix-сокет `/run/anos-root-operator.sock`
  (0660 root:anos-kiosk, SO_PEERCRED: только uid 0/61000), одна строка JSON →
  `/bin/sh -c`, ответ `{rc, stdout, stderr, truncated}`, таймаут 600 с
  (до 3600), вывод до 200 КБ (голова+хвост).
- `/etc/systemd/system/anos-root-operator.service` (+ symlink в
  multi-user.target.wants), `/usr/local/bin/anos-root` — CLI. В системный
  промпт добавлено: `anos-root 'команда'` одной строкой.
- Через чат: `anos-root 'id'` → `uid=0(root) gid=0(root) groups=0(root)`.
- `image/build-kiosk.sh` дополнен установкой этих файлов.

### State-слой (v36–v39)

- overlayfs поверх `/etc`, `/usr`, `/var`, `/home`, `/opt`; upper+work лежат на
  носителе (не в Сейфе): `/run/anos-firmware/ANOS/state/layers/<слой>/{upper,work}`.
  Верхние слои переживают перезагрузку (пока Сейф открыт, носитель rw).
- `/opt/anos/bin/anos-state.py` (CLI: `/usr/local/bin/anos-state`): `apply`,
  `detach`, `status`, `snapshot [NAME]`, `snapshots`.
  - `apply` идемпотентен: mount overlay, chmod корня upper по нижнему
    каталогу (иначе merged-dir 0700 → kiosk получает Permission denied),
    bind `/run/machine-id` на `/etc/machine-id`, `systemctl daemon-reload`,
    запуск включённых через state юнитов (`/etc/systemd/system/*.wants/*`,
    чей symlink лежит в state-upper).
  - `detach` снимает слои перед блокировкой Сейфа (иначе carrier нельзя
    перевести в ro).
- Триггер: **`anos-vault.py`** после успешного unlock/enroll вызывает
  `anos-state.py apply`, а в начале `lock()` — `detach`. Path-юнит (`PathExists`)
  не срабатывал на mount-событие — его убрали (v38).
- Проверено: `/etc/anos-state-test` создан до перезагрузки, после reboot +
  PIN появился; после `systemctl restart anos-kiosk` (lock→detach, carrier ro)
  и повторного PIN слои вернулись. `anos-state snapshot v39-init` (1144 Б) и
  `webdav-working` (2296 Б) в `/run/anos-firmware/ANOS/state/snapshots/`.

### WebDAV через чат (прототип)

- Задача из чата «Сделай на этой машине WebDAV…»: агент сам создал
  `/etc/systemd/system/anos-webdav.service`, `/usr/local/sbin/anos-webdav-prepare`,
  запустил `/usr/bin/rclone serve webdav /srv/webdav --addr 0.0.0.0:8080 --config /dev/null`
  и `systemctl enable anos-webdav.service`.
- `/etc` и `/usr/local/sbin` — в state-слое; `/srv` в rootfs ro, поэтому
  prepare монтирует tmpfs на `/srv` и bind `/var/lib/anos-webdav` → `/srv/webdav`
  (каталог в state `/var`). README.txt создан.
- Проверено: PROPFIND → 207, GET `/README.txt` → 200 (и до, и после reboot);
  после перезагрузки и PIN сервис поднялся сам (start_state_units).
- Снимок состояния с работающим WebDAV: `webdav-working`.

### Таймауты (v40–v41)

- Чат-задача обрывалась на **90 с** («OpenCode не ответил за 90 секунд»):
  первый WebDAV-прогон успел всё сделать, но ответа пользователю не получил.
  В v40 таймаут → **15 мин** (`900_000`), `steps` агента 24 → 48.
- Но авто-блокировка Сейфа через 300 с без ввода убила бы долгую задачу.
  В v41 `SIGUSR2` от swayidle при активной задаче не завершает приложение:
  `idlePending=true`; после её конца — снова 300 с до блокировки.
- Проверено: задача со `sleep 100` завершилась успешно (>90 с). Задача
  `sleep 350` (начата 16:09:17 MSK) — на 300-с idle-событии (16:11:42)
  Сейф остался открыт, задача продолжилась и в 16:15:23 завершилась
  «сон завершён». Снимок `v41-validated`.

## Сборки (локально `image/out/anos-acer-ab-vN/`)

| сборка | manifest version | root sha256 (нач.) | generation (нач.) | примечание |
|---|---|---:|---:|---|
| v35 | 35 | 0c841369… | d684f124… | root-брокер + промпт |
| v36 | 36 | d3afb212… | 740f0820… | state (не загружалась) |
| v37 | **36** | cebb672b… | 32520a21… | detach в lock; manifest version сбился (=36) |
| v38 | 38 | 18dd86e6… | e9c20912… | apply из vault; path-юнит убран |
| v39 | 39 | 7cd4fa38… | 5dda2beb… | фикс прав upper → state заработал |
| v40 | 40 | a6239f3e… | d5530d7d… | timeout 15 мин, steps 48 |
| v41 | 41 | 41613bad… | fd2f56a7… | idle-lock откладывается на время задачи |
| v42 | 42 | 421bdf6a… | 1b18fb88… | lock переживает EBUSY remount-ro (предупреждение в journal) |
| v43 | 43 | e2a1871d… | 7b58476c… | постоянная сессия: vault-каталог + --session |
| v44 | 44 | a4bdeb2a… | 2a58a5a1… | id сессии ses_anos_operator |
| v45 | 45 | 159557db… | 623f6ddf… | оркестратор: субагент researcher + task |
| v46 | 46 | 30b4017d… | 81ae2aa0… | anos-state restore + anos-cloud-config |
| v47 | 47 | b6eae32c… | 8bd390f1… | restore: разрешены symlink-элементы снимка |
| v48 | 48 | 390dbbac… | 4b0143e3… | авто-reconcile облачного конфигуратора |
| v49 | 49 | cd907133… | 6dc451c9… | облако opt-in: cloud-config.json, enable/disable |
| v50 | 50 | e16e821e… | 99bcee31… | Ed25519-подпись manifest и её проверка |
| v51 | 51 | 19c84cd1… | 4fc71fd8… | anos-printer — IPP-прототип через чат |
| v52 | 52 | 7c42c57f… | 43e27e20… | обход HTTP_PROXY для IPP/WebDAV |
| v53 | 53 | f295d798… | — | чистый образ: удалён lab-SSH (unit, ключи, want) |
| v54 | 54 | 7d14230a… | 96c54be9… | v53 + anos-clean-smoke (авто-reboot через 180с без chat-ready) |

Скрипты: `recovery/build-v35.sh` … `build-v54.sh`. В слотах — v52 (активен) и v54 (чистый smoke).



## v42: EBUSY при remount carrier в ro после state-слоя

После v41 при idle-lock (16:20) выяснилось: `mount -o remount,ro /run/anos-firmware`
возвращает EBUSY, если state-слой до этого стоял. Vault lock падал с
«Сейф недоступен…», kiosk уходил в цикл рестартов. Наблюдения: у процессов
в собственных mount namespace (polkitd) остаются копии overlay-монтов
`/var`, `/usr` с upper на носителе; после их убийства EBUSY не уходит.
Поиск открытых файлов/отображений на носителе ничего не дал (кроме
`/run/anos-firmware-mount.lock` — это /run). Причина до конца не ясна
(предположительно счётчик writers/remove_count ext4).

В v42 `lock()` ловит исключение remount-ro, пишет в journal
`anos-vault: carrier stays rw: ...` и ПРОДОЛЖАЕТ блокировку: Сейф
закрывается (лук закрыт/снят, carrier-open удалён), PIN-гейт показывается.
Проверено: после unlock → 300с idle → lock прошёл (2 предупреждения),
kiosk показывает vault-gate. Цена: носитель остаётся rw, пока так.
Это надо починить (см. «Что дальше»).


## v43–v44: постоянная сессия OpenCode

- v43 (`apps/ai-shell/main.cjs`): рабочий каталог — `ANOS_VAULT_DATA/opencode/work`,
  HOME/XDG_STATE_HOME/XDG_DATA_HOME/XDG_CACHE_HOME — `ANOS_VAULT_DATA/opencode/*`
  (раньше всё это жило в удаляемом taskDir); CLI запускается с `--session <id>`.
- Первый id `anos-operator` отклонён: `Expected a string starting with "ses"`.
  v44: id `ses_anos_operator`.
- Если сессию уже создали ручные CLI-прогоны (без MCP-конфига), app-прогон
  падал «OpenCode завершился без ответа». После удаления
  `/run/anos-vault/session/data/opencode` и нового сообщения через чат
  сессия создалась штатно (в БД одна session_v2 ses_anos_operator).
- Проверено: «Запомни кодовое слово «каракатица» …» → «Запомнил.»;
  затем `systemctl restart anos-kiosk` → gate → PIN → приложение стартует
  заново (app-история в памяти пуста) → «Какое кодовое слово…» → «Каракатица.»
  Значит, сессия переживает перезапуск киоска и доступна после нового unlock.


## v45: оркестратор — субагент researcher

- В `agent/opencode/opencode.json` добавлен агент `researcher` (mode: subagent,
  steps: 20) с системным промптом «субагент-исследователь».
  В системный промпт assistant добавлено: для сложных задач делегировать
  через инструмент task (subagent_type: researcher; есть встроенные Explore, General).
- Проверка через чат: «делегируй субагенту researcher … посчитать число
  файлов в /etc». Агент вызвал task, появилась дочерняя сессия
  `ses_d7b12cfb3ffenNL4el6zL6DhQR`; ответ: «Задачу выполнил субагент researcher»,
  число 231 (as kiosk) / 232 (root) — перепроверено anos-root.
- В session_v2 две сессии: ses_anos_operator и дочерняя; 21 сообщение.


## v46–v47: облачный конфигуратор и откат state-слоя

- `anos-state restore NAME` (v46+): проверяет состав снимка (только
  layers/*/upper; в v47 разрешены symlink-элементы — иначе `systemctl enable`
  wants-ссылки отвергались), делает detach, подменяет `state/layers`
  (старый — `layers.before-restore`), применяет; при ошибке возвращает
  старый слой; после успеха удаляет backup.
- `/opt/anos/bin/anos-cloud-config.py` → `/usr/local/bin/anos-cloud-config`.
  WebDAV-учётка из `/run/anos-vault/session/data/webdav.json`
  (`https://192.168.50.138:18443/`, ac23); облачная папка `/anos-config/`.
  Команды: `push [NAME]` (новый локальный снимок состояния → версия N,
  `state-NNNN-name.tar.gz` + `manifest-NNNN.json` + `manifest.json`),
  `list`, `pull N`, `restore N`, `status`.
- Стенд облака: старый rclone-процесс (cwd удалён) остановлен; на Mac
  запущен `lab/cloud-dav.py` (минимальный WebDAV TLS, root `lab/ac23-cloud`,
  самоподписанный сертификат lab/ac23-cloud.crt/key) на порту 18443.
- Проверено: push → v1 (3036 Б, sha a46fde1f…), list; pull 1;
  `anos-cloud-config restore 1` → rc0, 6 overlay, webdav active.
  Создан `/etc/anos-rollback-test` → restore 1 → файл исчез (GONE).
- Замечание: при restore tarfile.extractall даёт DeprecationWarning Python 3.14 —
  пока безвредно.
- v42-дефект EBUSY: один раз (v46, 17:06, idle lock до restore) носитель
  ушёл в ro. Но после `anos-cloud-config restore 1` (detach+apply) в
  v47 idle lock 17:11 снова дал два `carrier stays rw`. В этот момент
  оставались копии overlay-монтов `/srv/webdav` в 7 mount-namespace
  (systemd, udevd, networkd, resolved, logind, NM, polkitd) и /var у
  polkitd. Ручная чистка (nsenter umount, kill polkitd) и proactive-clean
  до первой попытки remount тоже дали EBUSY. Причина не найдена; v42-
  страховка остаётся (Сейф закрывается, gate показывается, carrier rw).


## EBUSY: диагностика kprobe (17:29)

Проверено на v47 после reboot/unlock:
- До unlock: `mount -o remount,rw` затем `remount,ro` — успешно (writer count 0).
- После unlock (state apply) remount ro → EBUSY (v42 warning). Persistent ≥90 c.
- BTF `/sys/kernel/btf/vmlinux`: super_block.s_remove_count (offset 1112),
  mount.mnt_id (300), vfsmount→mount id +268.
- kprobe на `sb_prepare_remount_readonly`: s_remove_count = **0** → не причина.
- kretprobe `mnt_get_writers` → **ret=1**, entry id=45 → основной
  `/run/anos-firmware` mount (id 45): один висящий writer.
- Трассировка `mnt_want_write`/`mnt_drop_write` (id=45) за unlock+20 c: 26/26
  — баланс. `mnt_want_write_file`/`mnt_drop_write_file`: 3/3 — баланс.
- `mnt_get_write_access`/`mnt_put_write_access` за unlock+20 c: сильный
  дисбаланс для id45 (33 vs 6) и многих других id. Это также путь overlayfs
  `ovl_get_write_access()`/`ovl_put_write_access()` (fs/overlayfs/util.c).
  Локализовать, кто не парный, пока не удалось.
- После диагностики tracing выключен, state-слой снова применён (6 overlay).
- **17:38: владелец принял риск** — EBUSY не чиним; v42-fallback остаётся,
  переходим к авто-reconcile облачного конфигуратора.


## v48: авто-reconcile облачного конфигуратора

- `anos-cloud-config reconcile`: читает облачный `manifest.json`, сравнивает
  его version c `state/cloud-applied.json`; если облако новее — `pull` +
  `anos-state restore` + запись applied. Облако недоступно/ошибка — состояние
  не меняется. `push` теперь сразу пишет applied (локальное состояние = снимок).
- `anos-vault.state_apply()` после `anos-state apply` запускает
  `anos-cloud-config reconcile` (timeout 20 c, ANOS_CLOUD_TIMEOUT=4).
- Проверено: 1-й unlock v48 — «облако новее (1 > 0), применяю»;
  затем «актуально (версия 1)»; `push` v2 (3154 Б) + сброс applied на 1 →
  unlock → «облако новее (2 > 1), применяю» → applied=2.
- Офлайн: остановили облако → unlock прошёл за 2.9 с, в journal
  `<urlopen error [Errno 111] Connection refused>` (URLError не обёрнут
  внутри reconcile, но unlock не страдает; exit code 1). Облако перезапущено.


## v49: облако — opt-in (по умолчанию выключено)

- Новый переключатель: `/run/anos-vault/session/data/cloud-config.json`
  (`{"enabled": true|false}`); команды `anos-cloud-config enable|disable`.
  Файла по умолчанию нет → конфигуратор выключен.
- Без enabled: `reconcile` тихо возвращает 0 (в journal ни строки); прочие
  команды — «облачный конфигуратор не включён — включите: ...» (rc 2),
  `status` — «выключен».
- Учётные данные webdav.json теперь читаются лениво (`_connection()`):
  раньше импорт модуля без webdav.json давал FileNotFoundError. reconcile
  ловит FileNotFoundError → «облако не настроено», URLError → «облако
  недоступно», без traceback.
- Проверено на v49: после reboot+unlock (cloud-config.json нет) в journal
  только «Started anos-vault», 6 overlay, ошибок нет; `status` — выключен;
  `list` — rc 2 с сообщением; `enable` → list видит версии 1 (3036 Б) и
  2 (3154 Б); `reconcile` → «актуально (версия 2)»; `disable` → unlock тихий;
  `enable` → unlock → в journal «reconcile: актуально (версия 2)».
- Сейчас на Acer облачный конфигуратор включён после теста (enable).
  По умолчанию для нового устройства — выключен.


## v50: подпись облачного manifest (Ed25519)

- Ключ устройства генерируется при первом `push` (openssl): 
  `/run/anos-vault/session/data/cloud-keys/ed25519.pem` (0600) и
  `ed25519.pub.pem`; приватный ключ в Сейфе, в облако не уходит.
- `push` подписывает сырой manifest (`openssl pkeyutl -sign -rawin`) и кладёт
  `manifest.json.sig` и `manifest-NNNN.json.sig` рядом с manifest.
- `pull`/`restore` проверяют подпись manifest версии (неподписанную не скачать).
- `reconcile` при отсутствии/несовпадении подписи пишет в journal
  «подпись manifest отсутствует/недействительна — отклонено» и НЕ меняет state.
- Проверено: после v50 первый unlock — legacy v2 без .sig → «подпись manifest
  отсутствует — отклонено» (state применён, 6 overlay). `push` → v3
  (3394 Б, sha d7d1c2a8…), ключ создан. reset applied→2 и unlock →
  «облако новее (3 > 2), применяю» → применена v3. Подмена manifest.json
  (version 4, старая подпись) → unlock → «подпись manifest недействительна —
  отклонено», applied остался 3. Вернули оригинал → «актуально (версия 3)».


## v51–v52: «настрой принтер» через чат (виртуальный IPP)

- Новый CLI `anos-printer` (`/opt/anos/bin/anos-printer.py`, symlink
  `/usr/local/bin/anos-printer`): `discover` (avahi-browse `_ipp._tcp`),
  `set URI [--name]`, `status`, `print FILE`, `test` (генерирует тестовую
  PDF), `clear`. Конфиг — `/etc/anos/printer.json` (state-слой).
- IPP без драйверов: Get-Printer-Attributes (0x000B), Print-Job (0x0002),
  HTTP POST application/ipp.
- Стенд: на Mac `lab/ipp-sim.py` — простой IPP-сервер
  `ipp://192.168.50.138:8631/ipp/print`, задания в `lab/ipp-jobs` (job-0042…).
- Проверено по SSH: set → status (accepting=True, pdf=True); test → №42
  (446-байтный PDF); после reboot+unlock `/etc/anos/printer.json` сохранился,
  test → №43.
- Через чат (v51): «Настрой принтер ANOS: адрес … сохрани как принтер по
  умолчанию и напечатай тестовую страницу» — агент сделал discover (avahi: пусто),
  set, status, test → задание №44; после reboot+unlock конфиг на месте,
  test → №45.
- Нюанс: в окружении агента HTTP_PROXY=http://127.0.0.1:12334 — urllib шёл
  на прокси. Агент обошёл через NO_PROXY. В v52 `anos-printer` и
  `anos-cloud-config` используют ProxyHandler({}) → с фиктивным HTTP_PROXY
  test → №46, list — работает.
- Ограничение: Avahi-объявления не было → discover пуст; адрес передавали
  в сообщении. Физического принтера нет — прототип на виртуальном IPP.


## v53–v54: «чистый» образ без lab-SSH

- v53 из v52: удалены `/etc/systemd/system/anos-lab-sshd.service` и его
  want-ссылка, весь `/etc/anos-ssh` (authorized_keys, host_ed25519, sshd_config).
  `ssh.service`/`ssh.socket` остаются замаскированы на `/dev/null`.
  CDP-порт — только от /run dropin (в образ не входит; после reboot нет).
  lab slot-profile/status оставлены (Wi-Fi профиль).
- v54 = v53 + `anos-clean-smoke.service`: через 180 с, если нет
  `/run/anos-kiosk/chat-ready.json`, делает `systemctl reboot --no-block`.
  Это только тестовый слой (без PIN мы не можем подтвердить trial).
- Проверено: активен v52 → arm v54 → reboot. Порт 22: CLOSED на t=1 с,
  снова OPEN на t=226 с. После возврата: `anos.generation=43e27e20` (v52),
  boot.cfg active=v52 + candidate=v54, `trial.env` = `anos_trial=used`,
  uptime=217 с. Значит v54 дошёл до multi-user (smoke-unit сработал) и
  автоматически вернулся на v52. После этого unlock v52 и
  `firmware-package cancel` → candidate убран.
- Осталось: вход PIN на чистом образе (нужен владелец) и сухой прогон
  сценариев через UI на v53/v54.


## Проверка сценария «откат через чат» (18:41, v52)

- `anos-cloud-config push` → облачная версия 4 (4057 Б, sha 0e1edd0a…,
  snapshot state-0004-20261217-184109.tar.gz).
- В чат: «… проверить облачные версии … откатись на предыдущую версию — 3 —
  через anos-cloud-config restore 3». Агент: `list` (1..4) → `anos-root
  'anos-cloud-config restore 3'` → скачан cloud-v0003 (3394 Б, подпись
  проверена), state восстановлен.
- Подтверждено: `/etc/anos/printer.json` исчез (он был в v4), версия 3
  применилась. После reboot+unlock состояние v3 сохранилось: reconcile
  пишет «актуально (версия 4)» (applied=4, manifest=4).
- Нюанс: `restore` НЕ обновляет `cloud-applied.json`: после отката на 3
  applied остаётся 4. Поэтому reconcile не возвращает 4 обратно (удобно для
  отката), но поле applied не отражает фактическое состояние. Надо добавить
  `anos-cloud-config rollback N` (restore N + push новой версии) или
  исправлять applied.
- После проверки вернулись на v4: `anos-cloud-config restore 4` (по SSH) —
  /etc/anos/printer.json снова на месте, 6 overlay.

## Что дальше

1. EBUSY remount-ro — риск принят владельцем 17:38; v42-fallback остаётся.
2. Подпись manifest сделана (v50); надёжность ключа = Сейф (PIN).
   Нет механизма ротации/отзыва ключа; версия проверяется по cloud-applied.
3. Прототип «настрой принтер» сделан на виртуальном IPP (v51–v52);
4. До DoR-H: чистый образ без lab-SSH/CDP, сухой прогон сценариев через UI.

## Осторожно

- After reboot `/run` (включая lab-cdp drop-in и туннель) теряется; CDP
  включается заново: drop-in `/run/systemd/system/anos-kiosk.service.d/lab-cdp.conf`,
  `systemctl daemon-reload && systemctl restart anos-kiosk`, PIN через
  `/run/anos-vault-control.sock`, tunnel ssh -N -L 9222.
- `state detach` не снимает вторичные mount поверх слоёв (например tmpfs
  `/srv` и bind `/srv/webdav` от WebDAV); они переживают lock и после
  повторного apply сосуществуют. На работу проверено.
- После v36/rearm нумерация manifest сбилась: v37 имеет version 36.
  У v38+ версия снова совпадает с меткой.
