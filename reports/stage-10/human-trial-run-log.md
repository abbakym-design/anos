# Журнал сухого прогона на чистом v53 — 17.12.2026

- 19:45 — владелец ввёл PIN на v53 (сообщено). Снаружи: TCP 22/9222 закрыты,
  ping OK; WebDAV 8080: PROPFIND 207, GET README 200 (без прокси).
- 20:37 — владелец прислал фото AI Shell: `# active=a4b5b172…` → v53
  подтверждён (evidence/v53-active-IMG_9300.HEIC).
- 20:37 — владельцу предложен сценарий 1 (WebDAV): отправить в чат
  «Проверь WebDAV-сервер… положи /srv/webdav/dryrun.txt…».
- 20:37 — проба с Mac: GET http://192.168.50.55:8080/dryrun.txt → 404
  (задача ещё не выполнена).
- 20:43 — владелец: оператор ответил «всё получилось»; файл 2 байта, root:root,
  права 644, содержимое «ок».
- 20:43 — проверено с Mac: GET dryrun.txt → 200, Content-Length 2, тело b'oK';
  PROPFIND 207 (dryrun.txt в списке). Сценарий 1 (WebDAV через чат на чистом
  v53) — PASS.
- 20:44 — владелец: «Принтер уже был, статусы все true, тестовая отправлена …47».
- 20:46 — на Mac: lab/ipp-jobs/job-0047-anos-printer-test-_ztgdvis.pdf.pdf
  (446 Б, 20:44) — Сценарий 2 (принтер через чат на чистом v53) — PASS.
- 20:49 — владелец: «Откат выполнен - код 0» (anos-cloud-config restore 3).
- 20:49 — с Mac: dryrun.txt 200 (2 Б), README 200. Прямой проверки сразу после
  restore нет: bind /srv/webdav переживает state detach/apply и держит старый
  overlay (известная особенность). Достоверная проверка — после reboot+PIN:
  ожидаем dryrun 404, README 200.
- 20:50 — владелец прислал фото AI Shell (evidence/v53-rollback-IMG_9301.HEIC):
  `anos-cloud-config restore 3` → код 0; скачан cloud-v0003 (sha d7d1c2a8…, 3394 Б),
  подпись проверена; state восстановлен; `/etc/anos/printer.json` исчез;
  восстановлены /etc/anos-state-test, anos-webdav.service, prepare, README.
  Владелец: «ещё не перезагружал».
- 20:51 — с Mac после restore: dryrun.txt 200 (stale /srv bind); ждём reboot.
- 20:52 — 8080 открыт, но dryrun и README 404, листинг пуст; 20:53 — 8080/22/9222
  закрыты, ping есть. Похоже на перезагрузку (lock→detach→shutdown); ждём PIN.
- 20:54 — владелец: «Ребут прошел». Снаружи: 22/9222 закрыты, 8080 OPEN;
  dryrun.txt → 404, README.txt → 200. Откат на v3 пережил reboot; Сценарий 3
  — PASS. DoR-H выполнен.
