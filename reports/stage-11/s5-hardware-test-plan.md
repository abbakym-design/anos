# Aspire S5 — план финального теста (после доступа владельца)

Образ: `image/out/anos-installer-v70.img` (5.6 GB, sha256
`12916d2d…`).  Предварительно: на S5 сделать backup нужных данных; не
форматировать разделы с Windows/данными.

1. Записать образ на USB (не на S5-диск!): `sudo dd if=… of=/dev/rdiskN
   bs=16m` (выбрать диск по `diskutil list`, проверить дважды).
2. S5: UEFI, Boot Menu → USB.  На текущем этапе Secure Boot **не
   поддерживается** — если он включён, firmware откажет в запуске; для
   теста временно выключить в UEFI setup (и вернуть после).
3. English wizard: выбрать раздел ANOS ≥10 GiB, не Windows; YES; PIN;
   пустой ключ.  Дождаться `Installation complete`.
4. Reboot без USB.  Ожидание: systemd-boot → PIN-гейт → PIN → AI Shell.
   Проверить English system/locale (`locale`), RU/EN переключатель
   (Alt+Shift).
5. Сохранность данных: до/после проверить, что Windows-раздел и файлы
   на других разделах не изменены; загрузка Windows (boot manager) —
   отдельный незакрытый вопрос.
6. A/B на реальном железе (после сети): `anos-update install --source …`
   → reboot → PIN → chat-ready → confirm; затем rollback без PIN.
7. Собрать фото/скрины, `journalctl`, `bootctl`/efibootmgr, `/proc/cmdline`,
   сравнить с QEMU-эталоном.

Статус: ожидает владельца (S5 не подключён).  QEMU-часть этапа 11 закрыта.
