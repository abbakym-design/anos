# v55: сборка и первая QEMU-проверка (18.12.2026)

v55 = v53 (чистый, без lab-SSH) + принятые v9 app-файлы (без тестового каталога) +
`anos-update` + `anos-installer` + `anos-audio.service` + обновлённый промпт.

- manifest version 55; sha256 manifest = generation
  `7295aa75e8af4384c9b1679e045a47ebb7e387c98071665109a30f96a155420d`
- root sha256 `ded595ef9aca222dbd5d898014eb4078f09b92e0721e52e85dfc27f00949402e`
  (с verity-деревом), initrd `3f0e568e…`.
- Удалены `/opt/anos/apps/ai-shell/browser.cjs`, catalog-фикстуры.
- В корне: `/opt/anos/bin/anos-update.py`, `/opt/anos/bin/anos-installer.py`,
  симлинки `/usr/local/bin/anos-update|anos-installer`, unit-файлы
  anos-update-check.{service,timer}, anos-installer.service, anos-audio.service.
- `firmware-package verify` — Verified firmware version 55.

## QEMU (BIOS, direct kernel boot)

`qemu-launcher` из /Applications/UTM.app (10.0.12; копия lab/vm/runtime/UTM.app
не прошла code signing policy). 2 vCPU, 4 GiB, TCG, tmp 5 GiB virtio-диск
с ext4-carrier (UUID 11111111-2222-4333-8444-555555555555), в нём слот v55.
`-kernel v55/vmlinuz -initrd v55/initrd.img -append "… anos.generation=… anos.carrier=… anos.root_sha256=… console=ttyS0,115200"`.

Через 90 с в serial.log: `Debian GNU/Linux 13 anos-acer ttyS0` и `anos-acer login:`
→ система дошла до обычного multi-user. Это подтверждает загрузку нового root v55
(в QEMU без NIC и без `anos.installer=1`; мастер установщика в этом прогоне не
проверялся).
Осталось проверить UEFI/systemd-boot и сам мастер (`anos.installer=1`).

## QEMU с anos.installer=1 (18.12)

Повторный direct-kernel boot v55 с `anos.installer=1` (тот же 5 GiB virtio-диск
без разделов) — на экране (QEMU screendump) появился английский мастер:

```
ANOS installer — English wizard
UEFI x86-64 computer; the screen is a text console.
Available partitions (other partitions are not touched):
No usable partition found. Create a partition in the disk tool first.
```

Скриншот: `reports/stage-11/evidence/v55-installer-qemu.png`.
Значит `anos-installer.service` (ConditionKernelCommandLine=anos.installer=1)
стартует, киоск перехватывает консоль. «No usable partition» ожидаемо: у QEMU
был один цельный virtio-диск без таблицы разделов. Проверка списка разделов,
выбора, PIN/ключа и записи — впереди.

Примечание: после первого прогона найден и удалён оставшийся литерал «Пробная вкладка» в smoke-проверке main.cjs (из-за него ломался grep в apply.sh). v55 пересобран: gen 7295aa75…, root ded595ef…, initrd 3f0e568e…. QEMU-скриншот мастера снят на предыдущей редакции (a1830f53…): отличие только в одной строке smoke-теста.

## Успешный прогон мастера (QEMU, MBR-цель 6 GiB)

После серии исправлений (важное: `firmware-package` в образе без расширения —
SourceFileLoader; `_load_firmware_package` падал на spec_from_file_location→None):
мастер прошёл полностью — выбор `/dev/vdb1` (номер 1) → YES → PIN дважды →
пустой ключ → mkfs.ext4 → копия слота → `Installed slot: 61a49055…` →
«No EFI System Partition found. Install the bootloader manually.» → «Installation
complete. Remove the USB stick and reboot.» → «PIN will be requested on the first
boot (vault enrollment)».

Скриншот: `reports/stage-11/evidence/v55-installer-complete-qemu.png`.
Что осталось: реально записывать PIN/vault и ключ (сейчас только считываются),
поддержка ESP/efibootmgr (в цель без ESP мы не писали загрузчик), тест UEFI.

Актуальная сборка v55 (с create_vault): gen 720047634a66d90e773b208ee5211a66453055bc4304d63f8923caeb69c893f7,
root d965720ff1dbc1781e95ed9be1d2c049c27ac9919e2cf9710cf9910de6536630.

## Vault + PIN в установщике (QEMU, gen 72004763…)

В установщик добавлен `create_vault`: LUKS2 (argon2id) 2 GiB файлом
`ANOS/session-vault/vault.luks` с тем же PIN, mkfs.ext4, каталог data
(uid 61000), `provider.json` с ключом (если задан).
Прогон: выбран `/dev/vdb1`, PIN 1234567890, ключ пустой →
«Creating the encrypted vault ...», «Vault created; the PIN will be required on
first boot.», «Installation complete. Remove the USB stick and reboot.»
Скриншот: reports/stage-11/evidence/v55-installer-vault-created-qemu.png.

## После установки: загрузка с цели

После успешного install (vault создан) загрузка с /tmp/v55target.raw (direct kernel, carrier UUID c8d3d30a…): serial доходит до `anos-acer login:` (ttyS0), но графический экран остаётся с логом ядра — kiosk/гейт не появился за ~130 c. До установки загрузка v55 с carrier тоже не показала kiosk (без installer flag); с `anos.installer=1` мастер работает. Надо выяснить причину (вероятно, kiosk в v55 после наших изменений / конфликт unit).
