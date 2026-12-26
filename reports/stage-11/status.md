# Этап 11 — статус 26.12.2026

## Актуальное состояние

- Stable A/B firmware: **v105** (`anos-updates`), S5 подтвердила 25.12:
  `activeVersion: 105`, slot `6d063ee1…`; canary также v105.
- UEFI installer: `anos-installer-v105.img.zst` в release `anos-installer`.
  Quick install и Advanced free-space (`F`) готовы.
- Evaluation VM: release `anos-vm`, v105 qcow2 (2,39 GiB) двумя частями;
  публичный PIN `1234567890`; загрузка с чистым OVMF проверена на VDS и на
  macOS arm64 (Homebrew QEMU 11.2, TCG) до English AI Shell.
- QEMU-проверки: actual-package smoke v105; Advanced free-space с
  Windows-подобными разделами (WINESP + Windows + 12 GiB unallocated → ANOS_ESP +
  ANOS, загрузка → PIN → AI Shell); Quick install v101 end-to-end.
- Аудит 24.12 (P0/P1/P2) закрыт: валидация меню установщика, явный режим,
  actual-package gate по manifest SHА, обязательный state snapshot, immutable
  release + `channel.json`, полный Python discovery, README current-state.
  Подробно: `audit-2026-12-24-remediation.md`.
- Надёжность: удалён stale `/opt/anos/bin` из state overlay, очищаются старые
  ESP-поколения, fallback удаляет zst после распаковки. После v104 это
  подтверждено на S5.
- Тесты на 25.12: 45 Python / 41 Node; gate и CI зелёные.

### Открыто

- Реальный Windows/NTFS (и BCD/Windows Boot Manager) и Secure Boot на
  физической машине не проверялись; Advanced free-space проверен в QEMU на
  симулированных Windows-подобных разделах.
- Матрица приёмки: AC-1 (новая редакция 26.12: холодный замер до PIN, затем Connection), AC-3 своя фотоколлекция,
  AC-4 платёж в учебной среде, AC-9 физическая печать, AC-15 минимальное
  оборудование.
- `docs/VM.md` проверена на VDS и Mac; для Mac использована OVMF 4M pflash-пара
  (Homebrew QEMU не дал x86_64 VARS).

18.12: диагноз kiosk exit 124 — Acer DRM-by-path; v56 (generic kiosk unit) собран (gen aee9e3f5…). QEMU v56 carrier: vault sock loops connection-reset (new-state); проверка на цели после install — далее.

18.12: собран UEFI installer-образ (v56 GPT: systemd-boot + carrier). OVMF boot → English wizard → установка на vdb3 → complete. Баг: в списке был ESP live-носителя (vda1); исправлено в v57 (targets скрывает весь live-диск), v57 собран (gen d771…), образ ещё не пересобран.

18.12: v57 пересобран (gen ae374fe0…, root 7e809114…; фикс попал в root только
через debugfs rm+write). После обновления initrd на ESP (deda4a0e…):
OVMF → меню (3 раздела цели, vda1 скрыт) → установка → PIN-гейт → PIN →
AI Shell первый запуск. Скриншоты: v57-uefi-installer-menu-fixed.png,
v57-uefi-pin-gate-qemu.png, v57-uefi-firstrun-qemu.png.

18.12: v58 = v57 + efibootmgr 18-2 / libefiboot+libefivar (Debian trixie).
OVMF-прогон: «UEFI boot entry 'ANOS' registered in NVRAM.» после записи
systemd-boot → vault → complete. gen 297992ff…, root 1492f85c….
Скриншот: v58-uefi-efibootmgr-qemu.png.

18.12: добавлены unit-тесты confirm/cancel A/B (`tests/scenarios/test_firmware_confirm.py`) и CI-шаг; local 3/3. Реальный reboot-цикл не проверен.

18.12: обнаружен разрыв A/B (boot.cfg GRUB) ↔ systemd-boot установщика; подробности update-systemd-boot-gap.md.

18.12: A/B QEMU trial — BootOrder OVMF починен bcfg mv 3 2; init=/bin/sh дал root-shell через serial; arm v63 выполнен после обходов (TMPDIR=/run, network ioctl, grub-editenv-заглушка); из-за нехватки места vault был перенесён в tmpfs и повредился при возврате → target требует переустановки. Детали: reports/stage-11/ab-update-qemu-trial.md.

18.12: v68 fixes LoaderEntryOneShot id (must be anos-candidate.conf; previously without .conf → ignored). QEMU reinstall attempt on same target hit persistent BootOrder ANOS pointing to target — need fresh target or reset BootOrder.

18.12: v70 — bootctl set-oneshot требуется аргумент; очистка теперь set-oneshot "". Также: PATH не экспортирован в init=/bin/sh (blkid не виден Python); build-v67/68 manifest version=64 (исправлено в v70).

18.12: v70 install→arm v71→candidate→PIN→AI Shell; entries после confirm = v71, candidate удалён (v70 fix подтверждён). Повторный BootOrder в UEFI Shell — проверка автоудаления слота не завершена.

18.12: подтверждено: после confirm v71 в slots остался только 6f0c… (v70 удалён), свободно 5.1G. Повторный boot без NvVars → UEFI Shell; след. арм v72 не выполнен.

18.12: после auto-cleanup v71 свободно 5.1G → v72 кандидат подготовлен без ручного удаления слота (0da2…, candidate entry в ESP).

18.12: v72 confirm подтверждён с NIC user (после PIN авто-вход в AI Shell, anos.conf=0da2…, candidate удалён). Первый запуск без NIC не доходит до chat-ready — важно для тестов.

19.12: v73 — в установщик добавлен пункт D (Disk tools): ntfsresize + parted: сжать NTFS и создать раздел ANOS без Windows; deps в root; unit 3/3, в QEMU init-shell инструменты запускаются; на реальном NTFS не проверено.

19.12: v74 — S5 BIOS SATA Mode=RAID (Intel IMSM RAID0); v73 не видел диск. Добавлены mdadm/mdmon (root+initrd) и сборка массива перед targets/attach; QEMU: mdadm 4.4 запускается, assemble_raids() OK (no RAID). На реальном массиве — следующий тест.

19.12: v74 на S5 не собрал RAID (тот же no usable partition; только sdc USB). v75: storage_diagnostics при пустом списке (lsblk/mdstat/mdadm verbose/detail-platform/dmesg), чтобы увидеть причину; напомнить про Fast Startup выкл. Windows.

19.12: v76 — при отсутствии разделов пишет полную диагностику в ANOS-DIAG.TXT на FAT ESP установочной флешки (скролл на S5 не работает); consoleblank=0; QEMU-проверено, файл создаётся. Далее: загрузить S5 v76 → забрать ANOS-DIAG.TXT.

19.12: v77 — после mdadm делает partx -a/-u для md* (массив уже active по mdstat, но lsblk не видел разделов); сохраняет ANOS-DIAG.TXT на ESP с причиной ошибки и fallback на ext4 carrier. QEMU no-target — файл пишется.

19.12: получен ANOS-DIAG.TXT (с ext4 carrier! ESP-запись снова не удалась): md126 active raid0 с md126p1..6 (C=103.0GiB ntfs). Причина — targets/_disk_parent смотрели только первого уровня; v78 рекурсивный обход md126 → p4. Выбор 103.0 GiB + D.

19.12: v78 дошли до D→C→12→SHRINK: ntfsresize успешно (91.0 GiB), но parted -s не принял YES_NO warning (UNHANDLED). v79 — parted на PTY с ответом Yes; QEMU-тест успешен (vdb1 200→99 MiB). C: уже усажен, партиция нет; повторить D→C→12 на v79 → p7.

19.12: v79 D→C→12→SHRINK успешно (p7 12GiB), install упал на ENOSPC при копировании initrd в 100MB Windows ESP. v80: пункт E — подготовить отдельный ANOS ESP (p6 15.2GiB recovery → mkfs.vfat ANOSESP+esp flag), install предпочитает его; mkfs.vfat добавлен.

19.12: v80 установил ANOS (p7), ESP ANOSESP p8, ANOS в F12; но boot → dracut emergency. Причина: initrd не делал partx после mdadm → нет by-uuid carrier. v81: partx+blockdev rereadpt+udev trigger в attach-root, partx добавлен в initrd. Нужна переустановка p7 (без D/E).

19.12: v81 переустановлен — снова dracut emergency; в F12 две ANOS (дубликаты). v82: mdadm udev rules добавлены в initrd; при таймауте carrier — очищенный экран с mdstat/by-uuid/partitions + sleep 600 для фото.

19.12: найдена причина неработающего partx в initrd: set -efu включает noglob (-f), цикл for md in /sys/block/md* был литералом → v81/82 правки не исполнялись. v83: set +f вокруг цикла. Диск был полон; старые installer images удалены (свободно ~40G).

19.12: v83 загрузился на реальном S5 (ANOS заработал). v84: USB-импорт через выбор файла (любая флешка/имя), удалён ANOSVPN special-case; loader timeout 5 + копия EFI/Microsoft для Windows Boot Manager; удаление дублей ANOS. Требуется переустановка p7 с v84.

20.12: после v84: меню есть только при выборе ANOS в F12, BootOrder не изменён, 4 ANOS и 2 Windows. Причина: efibootmgr не понимает --bootorder/--delete. v85: -o и -b XXXX -B. USB: обычная панель documents-only; новый диалог импорта проверить.

20.12: v85: меню работает, чистка ANOS — сообщение видел. Флешка после переформатирования видна в диалоге, но VPN/OpenCode не стартуют без ошибки. v86: USB-панель показывает все файлы; SSH возвращён (anos-lab-sshd, старый host key, key-only, Wi-Fi IP в UI). Ждём установку v86 для SSH-диагностики.

20.12: v86 дважды поставлен, Wi-Fi есть, SSH-строки нет. USB подтверждён как v86. Причина: /etc/anos-ssh 0700 → anos-kiosk existsSync false → sshAddress undefined. v87: dir 0755, sshAddress без existsSync (любой IPv4). Ждём установку v87 и IP для SSH.

20.12: SSH 192.168.50.102 отвечает, но Permission denied (publickey): authorized_keys не записали (неверный путь ~/.ssh в build). v88: правильный путь, файл 87B. Ждём установки v88 для SSH-диагностики VPN/OpenCode.

20.12: предложение по штатным обновлениям — reports/stage-11/update-proposal.md (нет update.json/UI, TLS off, delta base, staging /run, GitHub Releases).

20.12: SSH на S5 работает (192.168.50.102, v88). Файлы на флешке валидны: VPN vless→ hiddify proxy 204; OpenCode key→ models API 200, модель есть. Записаны в vault, перезапуск → PIN → hiddify и чат работают. UI-кнопка после v88 не проверена.

20.12: ПЕРВЫЙ РЕАЛЬНЫЙ OTA S5: v88→v89 через LAN; confirm после PIN, v88 удалён, v89 активен. По пути исправлены: рекурсивный _vfat_partitions (md126p8) и per-generation initrd/ vmlinuz в ESP (systemd_boot_sync). Опубликован GitHub release anos-updates; update.json прописан; check по HTTPS → current v89.

20.12: v90 = v89 + UI блок «Обновление ANOS» (IPC status/check/install/reboot через anos-root), /etc/anos/update.json по умолчанию GitHub; ассеты anos-updates заменены на v90 (check v89→доступно v90). Ждём PIN для install/rollback-теста.

20.12: ОТКАТ ПОДТВЕРЖДЁН на S5: v90 candidate → PIN не вводился → power cycle → v89 (313e), one-shot потреблён. candidate отменён; LAN watcher ждёт PIN для повторного arm v90.

20.12: v90 подтверждён на S5 после PIN/chat-ready (ba6f…): active=90, candidate=null, слот v89 удалён. UI обновления включён в v90; state сохранён. Откат v90→v89 до этого также подтверждён.

21.12: v91 — убран lab-SSH (ключи, unit, sshAddress скрыт); OTA v91 (12e7…, root 0826…) в anos-updates; ассеты 200. Ждём PIN для установки на S5.

21.12: VDS elba-hel: реальные ресурсы 3 vCPU/3.8GiB/20GB (апгрейд не применился). Установлены qemu/ovmf, pavel в kvm, runner v2.339.1 online labels anos-vds; env-check workflow success (run 50757039193).

21.12: VDS обновлён (3 vCPU/7.8G RAM/60G SSD). Runner online; v91 root+v91 pkg загружены; Linux-сборка v92 (test key) успешна, manifest 92 verify OK. Далее QEMU smoke.

21.12: цель целиком «полноценная система обновления» создана (goal-5b37…); план — reports/stage-11/update-system-plan.md. v92 Linux build test key OK; далее QEMU harness.

21.12: QEMU target v91 создан (GPT+ESP+carrier+known-PIN vault+systemd-boot). OVMF/KVM загрузка до PIN-гейта; sendkey PIN → chat-ready → anos-slot-confirm отработал. След: arm v92 test key + confirm/rollback.

21.12: QEMU A/B пройден (test key): v91→v92 confirm (active 619ad…), rollback→v91 (2b50…). Следующий: оформить как GitHub Actions workflow на self-hosted runner.

21.12: workflow anos-update-smoke.yml на self-hosted runner — run 50779500408 SUCCESS: автономно build v92→rebless→target→arm→confirm→rollback. Осталось: gate + canary/stable.

21.12: gate+каналы: lab/update_gate.py, publish-update-github.sh ANOS_CHANNEL=canary|stable, docs/UPDATES.md; надо прогнать smoke на новом HEAD.

21.12: gate PASS на 80a0813 (run 50781704974), v91 опубликован через gate в canary+stable; каналы работают. Остался финальный production OTA на S5.

21.12: production v92 (manifest 4820fffa…) — smoke 50783983293 SUCCESS, gate PASS canary+stable, выложен; надо установить на S5 через UI и подтвердить PIN.

22.12: S5 v92 подтверждён (UI «Установлена ANOS v92», candidate исчез). Цель закрыта. v93 — UI автоопрос+загруженная версия; smoke 50996239262 success, gate PASS, stable v93.

23.12: v95 в работе: i18n en/ru + языковой селектор, USB-импорт через встроенный список; production manifest 3b4efa6b…. Нужны smoke/gate/S5.

23.12: v95 выпущен (smoke 51266199668 success, gate PASS, stable manifest 3b4efa6b…). Ожидает проверки на S5: язык en/ru + USB-импорт.

23.12: v96 (clear Electron code caches at startup) выпущен: smoke 51276138561 success, gate PASS; stable publish retry после upload timeout — 201. S5: устранит старый renderer из кэша? проверить.

23.12 (v98): **S5 подтвердила** объединённый UI после слияния доработок
владельца из state-слоя с v96: English по умолчанию, Interface language,
встроенный USB-импорт; fullscreen, прогресс-бар, .txt-Верстак и расширенный
каталог моделей сохранены. Владелец: «Все заработало!».

24.12: аудит 24.12 прочитан, P0 (меню/режим/docs) исправлен; v102 (snapshot
mandatory, actual smoke + gate по manifest SHA, CI discovery).
24.12: v103 — безопасная публикация: immutable `anos-update-vN`, проверка,
legacy rolling и последним `channel.json`; S5 обновлена через дельту v100→v103.
25.12: v104 — state-shadow updater (старый `/opt/anos/bin` перекрывал новый),
очистка ESP, zstd cleanup; v105 — Advanced free-space, S5 подтвердила v105,
VM-образ `anos-vm` опубликован и проверен на VDS и macOS.
