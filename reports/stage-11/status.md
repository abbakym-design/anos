# Этап 11 — статус 18.12.2026

| П. | Что | Статус |
|---|---|---|
| 2 | Облачные изменения v5–v9 | принято кумулятивно; в исходниках; 35/35 |
| 1 | Убрать «Пробную вкладку» | код/тесты готовы (catalog-removal.md); cloud-патч `catalog-fix.tar.gz` готов; **не применён** (manifest v9) |
| 3 | Обновление базового образа | В QEMU подтверждены confirm (v65) и откат (v66 без PIN); v67 добавляет автоудаление старого слота после confirm и blkid-fallback. QEMU-прогон v67 — дальше |
| 4 | UEFI-установщик | v59 QEMU/OVMF: English-мастер → GPT → systemd-boot + ANOS в NVRAM → PIN-гейт → AI Shell; системная locale C.UTF-8. Windows/Secure Boot и UI-переключатель RU/EN не сделаны |
| 5 | GitHub | публичный репозиторий https://github.com/abbakym-design/anos; Apache-2.0; README/docs/CI; тег и pre-release v0.1.0-alpha.1; CI зелёный |

Ожидает владельца: сообщение в чат Acer (catalog-fix → apply.sh, reboot+PIN);
GitHub PAT; ответ, тот же ли Acer S5 или второй экземпляр.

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
