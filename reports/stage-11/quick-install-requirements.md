# Упрощённая установка: закреплённые требования (23.12.2026)

1. **Автопубликация установщика на каждый stable.** Для каждого stable-выпуска
   собирать готовый установочный образ (Quick install) и публиковать его;
   пользователь скачивает один файл, пишет на USB, загружается по UEFI.
2. **Обновление «с любой версии».** `anos-update install` пробует быструю
   дельту, а при несовпадении/отсутствии скачивает полный `root.ext4.zst`
   (штатный `firmware-package arm` проверяет SHA256 подписанного manifest).
   Для v99→v100 — одноразовый переход с полного root через VDS
   `anos-update install --source http://168.113.155.78:8091` (старый v99
   умеет брать `root.ext4` при отсутствии дельты); с v100 дальше работает
   новый zstd fallback.
3. **Quick install должен создавать ту же структуру**, что штатная установка:
   те же `/ANOS/slots/<generation>/{manifest,manifest.sig,vmlinuz,initrd.img,root.ext4}`,
   `boot.cfg`, carrier, `anos.generation/anos.carrier/anos.root_sha256`,
   системный UEFI entry и Сейф. Иначе сломаются OTA и state-guard. Проверять
   это smoke-тестом (install→boot→PIN→update→confirm).

Статус: п.2 реализован в v100 (smoke 51384152792, gate PASS, canary/stable);
ожидает S5. П.1 и п.3 — следующие задачи.

## Реализация 24.12.2026

- Quick install добавлен в `image/anos-installer.py`: пункт меню 1, выбор диска,
  ERASE, GPT + ESP 512 MiB + ANOS, затем тот же `install()` (слот, boot.cfg,
  vault, UEFI entry). Unit-тест инвентаризации диска в
  `test_installer_disk_tools.py`.
- v101: стабильный релиз (manifest …; smoke 51402182639).
- `lab/publish-installer-github.sh`: собирает installer из подписанного пакета
  (`lab/build-installer.py`), сжимает zstd (936 MB), публикует в rolling
  GitHub-релиз `anos-installer` (assets: img.zst + SHA256SUMS.txt).
- `lab/publish-update-github.sh` после stable-публикации автоматически
  запускает publish-installer (если Linux UEFI tools доступны).
- Первый опубликованный installer: `anos-installer-v101.img.zst`.

## QEMU end-to-end Quick install (v101)

На VDS запущен `anos-installer-v101.img` + пустой 12 GiB диск. Пройдено:
Quick install → выбор диска (/dev/vdb) → ERASE → PIN 1234567890 дважды →
полный OpenCode key skip. Установщик создал GPT: ESP 512 MiB `ANOSESP`,
ANOS ext4; слот `e0203a0a…` с 5 файлами; `boot.cfg` (active_root = SHA v101);
UEFI entry «ANOS»; `ANOS/session-vault/vault.luks`. Текст «Installation
complete». Затем таргет загружен без installer: появился английский PIN-гейт
v101, после PIN — English AI Shell. Схема совпадает с штатной.

Попутно: список дисков показывал zram0 (mounted) — добавлен фильтр
zram/loop/ram в `all_disks` (войдёт в следующий релиз).
