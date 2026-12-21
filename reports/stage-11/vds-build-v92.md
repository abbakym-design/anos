# Первая сборка обновления на VDS (Linux), 21.12.2026

- Base v91 root upload: `~/anos-ci/base/v91-root.ext4` (sha 082617…);
  пакет v91 (initrd/vmlinuz/manifest/sig/delta) в `~/anos-ci/base/v91`;
  deps mdadm/dosfstools в `~/anos-ci/deps`.
- Сгенерирован Linux-вариант build-v91 → v92 (заменены /Users/Pavel пути,
  debugfs/e2fsck на /usr/sbin, cp --reflink=auto, sha256sum; ANOS_MDADM/MDMON
  env; подпись test-private.pem). Временный скрипт
  `~/anos-ci/repo/recovery/build-v92-ci.sh`.
- Сборка успешна: manifest version 92, sha 383e43b2… (после исправления
  аргумента), verify тестовым pubkey OK; root 792e718c…, initrd 0b4a…
  (root недетерминирован — mtime; это ок для теста).
- Важно: production private key на VDS не загружался; используется
  тестовый Ed25519 ключ ~/anos-ci/keys/test-*.pem.
- Следующий шаг: QEMU/KVM harness — собрать target диcк v91 (slot+vault+
  systemd-boot) → arm v92 тестовым ключом → reboot→PIN→confirm/rollback.

## QEMU target v91 (21.12)

- На VDS создан GPT-диск 12G (ESP + carrier ext4): firmware-package initialize
  v91 (prod pub из root), known-PIN vault (create_vault, PIN для теста),
  systemd-boot + EFI/BOOT/BOOTX64.EFI, loader/entries/anos.conf, per-generation
  initrd/vmlinuz, UEFI vars.
- QEMU: OVMF 4M, KVM, q35, 4G, virtio-vga, nic user → загрузка дошла до
  PIN-гейта «Сейф сессий». Отправка PIN 1234567890 через monitor sendkey →
  chat-ready → `anos-slot-confirm.service` запущен и завершён успешно.
- Тем самым QEMU-harness для v91 работает; остаётся arm v92 тестовым ключом.
  Нюанс: для confirm тестового кандидата нужен test public key в
  /etc/anos/firmware-release.pem (сейчас prod) — это следующий шаг
  (собрать test-base v91 + v92 с test-pub, либо ручной confirm).

## QEMU A/B smoke (21.12, test key)

- Test-base v91 и v92 пересобраны с test-public.pem в /etc/anos/firmware-release.pem
  (verity/initrd/manifest пересчитаны, подпись test key). v91 gen 2b50e8b2…,
  v92 gen 619ad329…, v92 root 09dd3b57…
- target test-v91 загружен → PIN 1234567890 → chat-ready.
- arm v92 (update_slots arm-delta, test pub; host systemd_boot_sync с
  подменой SYSTEMD_BOOT_ESP/carrier; LoaderEntryOneShot=anos-candidate.conf
  записан в OVMF vars через virt-fw-vars) → boot v92 (anos.generation=619ad…).
- PIN → AI Shell → авто-confirm: boot.cfg active=619ad…, candidate исчез,
  остался один слот; active_root=09dd3b57….
- Rollback: второй target с кандидатом v92, после chat UI и без подтверждения
  (просто reboot, one-shot израсходован) → снова anos.generation=2b50… (v91),
  boot.cfg candidate остался.  Оба пути подтверждены в QEMU/KVM.
