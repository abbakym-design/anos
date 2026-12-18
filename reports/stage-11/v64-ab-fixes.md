# v64: исправления по итогам A/B QEMU trial

- установщик: `MIN_INSTALL_BYTES = 10 GiB` — отказ до mkfs, понятное
  предупреждение (нужны два слота root ≈3G + vault 2G + запас).
- `register_uefi_boot_entry`: после успешного efibootmgr --create читает
  `efibootmgr` и вызывает `--bootorder <ANOS>,<остальные>`, чтобы ANOS был
  первым в BootOrder. Ошибка — non-fatal.
- `firmware-package.prepare_trial`: если `grub-editenv` нет (systemd-boot
  установка), не падать; one-shot управляется systemd_boot_sync / bootctl.
- build-v64 из v62; gen 0faa49ae544c0e78098ddbe5b7a445dd2c0137d803bddfc49af01bd6b34ba2b1,
  root 102995cad240c608e595577268ae676ea7ca531cbf679c29626307590f1e3778.
- Unit-тесты `test_firmware_confirm.py` 4/4 OK.

Ещё проверить: переустановка v64 на target ≥12 GiB; arm v65? (любой новый
номер) → reboot → one-shot → confirm. После разрушения vault в предыдущем
прогоне текущий target надо переустановить.
