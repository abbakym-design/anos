# Загрузочно-установочный UEFI-носитель ANOS — проект (18.12.2026)

Цель п.4: с USB-носителя на чистом x86-64 UEFI-ПК (Acer Aspire S5) без
разработчика развернуть ANOS: мастер на английском, выбор раздела
(с сохранением Windows/данных), PIN, ключ OpenCode → после перезагрузки
рабочий ANOS. Система и загрузчик по умолчанию — English; чат — RU/EN.

## Носитель

Гибридный образ (пишется на USB через dd / balenaEtcher), GPT:

1. **ESP**, FAT32 ~100 МиБ: `EFI/BOOT/BOOTX64.EFI` (GRUB) + `grub.cfg`:
   `search --fs-uuid --set=root <uuid установочного carrier>` →
   `source /ANOS/slots/boot.cfg` (тот же A/B-механизм, что на Acer).
2. **Установочный carrier** ext4 (≥ 8 ГиБ): подписанный слот текущего
   релиза (`vmlinuz`, `initrd.img`, `root.ext4` + manifest/подпись) +
   `/ANOS/installer` (флаг) → cmdline `anos.installer=1`.
3. В live-режиме вместо киоска стартует `anos-installer.service`
   (root, до graphical.target), вывод на консоль/framebuffer (Python, меню
   текстом). После установки — reboot.

## Мастер (English)

1. **Target** — список дисков/разделов (`lsblk -J`), исключая USB-носитель:
   модель, размер, fs, label, свободно; Windows-разделы помечены.
   Предложение: только выбор существующего раздела или свободного места
   (не трогать остальные); «стереть весь диск» — отдельный явный выбор.
2. **Confirm** — «Selected partition will be formatted. ALL data will be lost».
3. **PIN** — 10–32 цифры, дважды, без эха. Установщик создаёт vault
   в `<target>/ANOS/session-vault/vault.luks` (LUKS2 + argon2id, как
   `anos-vault.enroll`), чтобы на первом запуске спросили этот PIN.
4. **OpenCode key** — скрытый ввод (можно пропустить → бесплатный тариф);
   кладётся в vault (provider.json), как обычные настройки.
5. **Install** — прогресс:
   - ext4 на выбранном разделе (label ANOS), UUID;
   - копируем слот из установочного carrier в `/ANOS/slots/<generation>`,
     проверяем SHA-256 по подписанному manifest;
   - `boot.cfg` через `firmware-package` (active=<generation>, active_root=…);
   - ESP: если есть — добавляем `/EFI/ANOS/grubx64.efi` и `grub.cfg`, запись
     `efibootmgr` (если есть; иначе fallback `/EFI/BOOT/BOOTX64.EFI`);
     если ESP нет — создать (GPT) в свободном месте;
   - `sync`, reboot.
6. Если установка сорвалась — прежний загрузчик/разделы не тронуты
   (разве что выбранный раздел; это в confirm).

## Реализация (план)

- `image/anos-installer.py` (Python, stdlib; без GUI-зависимостей) + юнит
  `anos-installer.service` (ConditionKernelCommandLine=anos.installer=1,
  Before=anos-kiosk.service), английские сообщения.
- `image/anos-installer.target`? не нужен.
- Сборка носителя: `lab/build-installer.sh`/`lab/build-installer.py` —
  собирает GPT-образ из готового пакета `image/out/anos-acer-ab-vNN`
  (vmlinuz/initrd/root.ext4/manifest) + GRUB-EFI + `grub.cfg`.
  Утилиты: `hdiutil`/`mkfs.vfat`? На сборочной Debian — `sgdisk`,
  `mkfs.vfat`, `grub-install --removable --efi-directory=...`.
- Тест: `lab/vm/boot-uefi.sh --disk <installer.raw>` (OVMF, 2 vCPU, 4 GiB)
  + виртуальный второй диск 20–40 ГиБ; по серийному журналу пройти мастер;
  перезагрузить (вынуть установочный диск) и проверить PIN-гейт → чат.
- Язык: grub, system locale, мастер — English. В `anos-kiosk` строки
  остаются RU/EN-переключаемыми, как сейчас.

## Открытые вопросы

- Как именно «сохранить Windows»: только не трогать чужие разделы и дать
  выбрать существующий/свободное место (без shrink NTFS) — предлагаю так.
- Нужен ли режим «стереть весь диск» (да — как отдельный пункт).
- Где брать GRUB-EFI для сборки (Debian-сборщик / пакет `grub-efi-amd64`).
- На каком физическом носителе тестировать (Acer S5 — тот же или второй).

## Статус реализации (18.12)

КАРКАС: `image/anos-installer.py` (меню: lsblk-список разделов, confirm,
ввод PIN дважды, ключ; mkfs.ext4; копия подписанного слота → boot.cfg;
копирование systemd-boot EFI и loader-записи), `image/anos-installer.service`
(ConditionKernelCommandLine=anos.installer=1), установка в build-kiosk.
Ещё НЕ реализовано: реальное создание vault с PIN в установщике (PIN пока
только считывается), сохранение ключа OpenCode в цель, создание ESP в
свободном месте, efibootmgr, сборка ISO/raw-образа (lab/build-installer.py),
тест в OVMF. Всё это — до готовности п.4.
