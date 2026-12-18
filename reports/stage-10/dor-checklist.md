# DoR-H — ВЫПОЛНЕН 17.12.2026 20:54 (чек-лист)

- [x] 1. Чистый образ без lab-SSH/CDP — v53 собран; v54 smoke: порт 22
      закрыт 226 с, система дошла до multi-user, авто-fallback на v52.
      [x] 19:45 владелец ввёл PIN на v53; TCP22/9222 закрыты; WebDAV с Mac 207/200
      (state применился). [x] 20:37 фото AI Shell: active=a4b5b172… (v53).
      [x] 20:54 UI dry-run v53 завершён: WebDAV ✅, принтер ✅, откат ✅.
- [x] 2. WebDAV через чат — v39, пережил reboot; 20:xx dry-run на v53:
      оператор создал dryrun.txt, с Mac GET 200 (2 байта), PROPFIND 207 — PASS.
- [x] 3. Принтер через чат — v51–v52, виртуальный IPP, job №44, пережил reboot;
      20:44 dry-run v53: job-0047 (446 Б), статусы true — PASS.
- [x] 4. Откат через чат — 18:41: v4→v3 через `anos-cloud-config restore 3`,
      /etc/anos/printer.json исчез, после reboot v3 сохранилась.
      [x] 20:50 фото AI Shell: restore 3 → код 0, v3 восстановлена, printer.json исчез.
      [x] 20:54 после reboot+PIN: 22/9222 закрыты, 8080 OPEN; dryrun 404, README 200.
- [x] 5. PIN-гейт, idle 300 с, 15-минутный лимит, отложение lock на время
      задачи (v41), «Стоп».
- [x] 6. Облако opt-in (cloud-config.json, по умолчанию выкл), подпись
      Ed25519, reconcile, offline — no-op.
- [x] 7. Регресс: node --test tests/scenarios/*.test.cjs — 36/36 (18:41).
- [x] 8. Документация: goal-and-dor.md, human-trial-protocol.md (черновик),
      operator-v35-v54.md, status.md.

**DoR-H выполнен 20:54 17.12.2026.** Все пункты 1–8 закрыты, сухой прогон
3 сценариев через чат на чистом v53 пройден (WebDAV, принтер, откат+reboot).
Можно начинать испытание «кожаным».
