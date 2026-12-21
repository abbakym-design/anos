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
