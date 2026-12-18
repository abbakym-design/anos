# v60: bridge firmware-package → systemd-boot

Закрывает разрыв из update-systemd-boot-gap.md.

Изменения:
- установщик добавляет /etc/fstab строку `PARTUUID=<esp> /boot/efi vfat
  umask=0077 0 0` и каталог /boot/efi (configure_esp_mount);
- firmware-package.py: `systemd_boot_sync(active, candidate, ...)`:
  - если есть /boot/efi/loader/entries/anos.conf — переписывает её на active;
  - при candidate пишет `anos-candidate.conf` и вызывает
    `bootctl --esp-path /boot/efi set-oneshot anos-candidate`;
  - при confirm/cancel (candidate=None) переписывает anos.conf и удаляет
    candidate-entry + вызывает `bootctl set-oneshot` (сброс).
  - вызывается из publish_config (GRUB boot.cfg продолжает писаться).
- При неудаче candidate: one-shot использован, systemd-boot вернётся к
  default=anos (active); после подтверждения chat-ready (confirm-ready)
  anos.conf уже указывает на candidate.

Сборка v60: gen 4a5216518503a58711003eb4aa224d0b364343818c3328de9c24d7c6bf1a1c54,
root 90cfcb36cf9065a6866ecd355b69f6dc342adc22acf7b8a9e459233d6b5ad878.

Тесты: tests/scenarios/test_firmware_confirm.py 4/4 OK (добавлен юнит-тест
systemd_boot_sync: arm → candidate entry + set-oneshot; confirm → promote,
удаление candidate), delta 3/3 OK.

Ещё не сделано: реальный QEMU цикл v60 install → arm v61 → reboot →
candidate → confirm. Это следующий шаг.
