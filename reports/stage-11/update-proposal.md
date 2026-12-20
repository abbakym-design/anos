# Предложение: штатные обновления ANOS как путь исправлений вместо USB (20.12.2026)

## Что уже есть в проекте

- `anos-update` (`image/anos-update.py`): `check`, `install`, `cancel`, `status`.
  Установлен в `/usr/local/bin/anos-update`, `/opt/anos/bin/anos-update.py`.
- Автопроверка: `anos-update-check.timer` (OnBootSec=2min, 6h), включена.
- Подпись: manifest.json Ed25519 + `/etc/anos/firmware-release.pem`.
  `firmware-package authenticate/verify_payload` проверяет подпись и SHA.
- A/B: `firmware-package arm|arm-delta|confirm|cancel`: новый слот,
  systemd-boot `anos-candidate.conf` + `LoaderEntryOneShot`, а после
  `chat-ready` — `confirm` и удаление старого слота. Откат — one-shot
  исчерпан → снова `anos.conf` старого слота.
- На QEMU/OVMF цикл v70→v71→v72, confirm, auto-cleanup, rollback подтверждён
  (reports/stage-11/ab-update-confirm-rollback.md, v70-cycle-qemu.md).
- Слоты 12 GiB на S5: ~2.9 GB root; после confirm старый слот чистится.

## Почему сейчас апдейта фактически нет

1. **Нет источника.** `/etc/anos/update.json` отсутствует в v88 → timer пишет
   `unconfigured` и молчит.
2. **Нет UI.** В `apps/ai-shell/*` нет упоминания обновления: только
   оператор может попросить `anos-update` через `anos-root`.
3. **TLS не проверяется.** `anes-update.py:_context()` ставит
   `check_hostname=False`, `verify_mode=CERT_NONE` (наследие стенда).
   Для интернет-источника это недопустимо.
4. **Дельта не привязана к базе.** `arm-delta` берёт root.ext4 текущего
   активного слота; в manifest нет base-generation. Для текущего одного S5
   можно публиковать delta от активного; для парка нужен выбор дельты/фолбэка.
5. **Staging во `/run`.** `cmd_install` создаёт TemporaryDirectory в /run
   (RAM): для полного root.ext4 (3.05 GB) мало. Для дельты (~0.4–0.7 MB)
   ок, но fallback на полный образ сейчас не влезет.
6. **Публикация не автоматизирована.** GitHub Release assets: 2 GB на файл;
   полный root.ext4 сжимается zstd до ~0.96 GB (проверено), но в 12 GiB
   разделе одновременно держать старый слот + пакет + распакованный root +
   новый слот слишком тесно. Реальное обновление — маленькие delta.
7. **Реальный A/B на S5 ещё не прогонялся** (только QEMU).

## Целевой пользовательский путь

1. Timer раз в 6 ч проверяет `…/manifest.json` + sig (HTTPS с проверкой CA),
   пишет `/run/anos-update-status.json`; UI показывает «Доступно vN».
2. Пользователь жмёт «Обновить» (или говорит агенту).
3. Скачиваются vmlinuz, initrd.img, root.delta.gz во временный каталог на
   диске (не /run!). Проверяются подпись и SHA.
4. `firmware-package arm-delta` создаёт слот-кандидат и переключает
   one-shot systemd-boot. UI: «Перезагрузить» (+ предупреждение о PIN).
5. Перезагрузка → PIN → AI Shell → chat-ready → `confirm-ready` подтверждает
   candidate, старый слот удаляется. Если не дошло до chat-ready — при
   следующей перезагрузке one-shot исчерпан → старый слот.
6. State-слой и vault не обновляются; PIN и данные сохраняются.

## Источник и публикация

**Рекомендация: GitHub Releases** публичного репо `abbakym-design/anos`.
У нас уже есть GitHub token в `.secrets/github-token`, релизы видны из S5 по
HTTPS. На каждый выпуск — тег `v0.x.y` и assets:
`manifest.json`, `manifest.sig`, `vmlinuz`, `initrd.img`, `root.delta.gz`
(от предыдущего released root), опционально `root.ext4.zst` (≈0.96 GB,
фолбэк, если хватит места).

URL проверки/скачивания:
`https://github.com/abbakym-design/anos/releases/latest/download/<name>`.
`latest` можно закрепить отдельным release-каналом / всегда публиковать
новый обычный release — решимпри реализации.

`lab/publish-update.sh` (новый):
- берёт собранный `anos-acer-ab-v89/`, active root v88, делает
  `make-root-delta.py v88-root.ext4 v89-root.ext4 root.delta.gz`;
- `firmware-package manifest` (version 89), подписывает
  `release-private.pem` → `manifest.sig`;
- создаёт/обновляет GitHub release и загружает assets через API;
- печатает SHA release-файлов.

Для локального пилота: `python3 -m http.server` на Mac (192.168.50.138) и
`anos-update install --source http://192.168.50.138:PORT`.

## Минимальные изменения

1. `image/anos-update.py`
   - strict TLS: `ssl.create_default_context()` без CERT_NONE;
   - `--source` оставить только как dev-флаг, в product URL из update.json;
   - staging: `CARRIER/.update-tmp` (после remount rw) или state-диск, с
     проверкой свободного места; /run не использовать;
   - перед `arm-delta` сверять active generation/sha с тем, от которого
     собрана delta (root.delta.<activegen>.gz либо отдельный подписанный
     `base`): иначе — понятная ошибка и вариант полного образа;
   - статус: добавить ошибки/прогресс в `/run/anos-update-status.json`.
2. `image/anos-update-check.timer` уже есть; проверить, что timer активен
   в v88 (`systemctl status anos-update-check.timer`).
3. `/etc/anos/update.json` с URL по умолчанию — в следующую сборку; на v88
   можно сначала настроить через SSH (state-слой survives).
4. UI AI Shell: блок «Обновление ANOS» в настройках: «Проверить»,
   «Доступно vN — обновить», «Перезагрузить». Для root-вызова использовать
   существующий `anos-root` (как у агента) или отдельный helper.
5. Документация: `docs/UPDATES.md` + отчёт прогона.

## План проверки (DoD)

1. После SSH на v88: `anos-update status`, `systemctl status
   anos-update-check.timer`, наличие `/run/anos-firmware`.
2. Собрать v89, сделать delta от v88; поднять локальный HTTP-сервер на Mac;
   `anos-update check/install --source …` на S5 → reboot → PIN → chat-ready →
   confirm → проверить `/run/anos-firmware/ANOS/slots` (остался один v89) и
   загрузку v89 после повторной перезагрузки. Это первое реальное A/B update
   на S5.
3. Негатив: подменить manifest (без подписи) → отказ; wrong delta → отказ.
4. Опубликовать v89 на GitHub Releases; прописать URL; дальнейшие исправления
   делать через `anos-update` и кнопку UI, **без USB-переустановок**.
5. Отдельно проверить откат: arm v90 → не вводить PIN → reboot → старт v89.
6. После confirm старый слот удаляется; постоянный откат после confirm не
   обещаем (места на два слота+state не хватает).
