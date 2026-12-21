# Полноценная система обновления — план и состояние (21.12.2026)

Цель: каждое исправление едет как проверенное подписанное OTA-обновление,
а публикация возможна только после автоматических gate.

## Этапы

- [x] OTA-клиент: check/install/cancel, подпись Ed25519, A/B, one-shot,
      confirm после chat-ready, откат, удаление старого слота.
- [x] Проверка на реальном S5: v88→v89 confirm, v90→rollback→v89, v90 confirm.
- [x] GitHub channel `anos-updates`, UI-блок «Обновление ANOS», alpha.3 release.
- [ ] Воспроизводимая сборка кандидата на Linux (VDS), не на Mac.
      -> v92 собран (test key), manifest verify OK (21.12).
- [x] QEMU/KVM smoke-harness v91→v92 (test key): arm → boot → PIN → confirm; rollback (21.12).
- [x] GitHub Actions self-hosted job (label anos-vds): build + verify + QEMU — run 50779500408 success (21.12).
- [x] Gate перед публикацией: lab/update_gate.py + ANOS_CHANNEL=canary/stable
      (verify, тесты, зелёный self-hosted smoke на HEAD, canary→stable).
- [~] Документация/каналы/gate — сделаны (см. update-gate.md); остался финальный production OTA на S5.

## Текущая инфраструктура

- VDS elba-hel (168.113.155.78), Debian 12, 3 vCPU / 7.8 GiB RAM / 60 GB.
  QEMU 7.2.22, OVMF, KVM; self-hosted runner 2.339.1 (labels self-hosted,
  Linux, X64, anos-vds), vds-env-check workflow success.
- Base на VDS: ~/anos-ci/base/v91-root.ext4 + v91 пакет (manifest, sig,
  initrd, vmlinuz, delta). Test key: ~/anos-ci/keys/test-{private,public}.pem.
- v92 test build on VDS: manifest 92, root 792e718c…, initrd 0b4a0f75…
  (временный build-v92-ci.sh, без production signing key).

- Production v92 прошёл gate (run 50783983293) и выложен canary→stable; ожидает установки на S5 (UI, затем PIN).
