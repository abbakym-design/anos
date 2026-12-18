# A/B update: подтверждение и откат проверены в QEMU (18.12.2026)

Свежий target 12 GB (GPT: EFI 209.7 MB / ESP 255.9 MB / TARGET 10.7 GiB),
установщик v64, PIN 1234567890.

1. **Установка v64:** в конце мастер вывел `UEFI boot entry 'ANOS'
   registered in NVRAM.` и `UEFI BootOrder: ANOS first.`
   (`evidence/v64-uefi-install-bootorder.png`). После `system_reset` в том же
   QEMU — без UEFI Shell — автоматически загрузился systemd-boot → PIN-гейт
   (`evidence/v64-after-install-auto-gate.png`). BootOrder-фикс работает.

2. **v65 candidate (arm).** root-shell получен через `init=/bin/sh` (serial
   unix socket), сеть — `modprobe virtio_net` + Python ioctl (10.0.2.15/24).
   В init-shell `lsblk` без udev показывает fstype=null, поэтому
   `systemd_boot_sync` не находил ESP; для теста вручную создан
   `loader/entries/anos-candidate.conf` (0c4fcc…, без init=) и выполнен
   `bootctl --esp-path … set-oneshot anos-candidate.conf` (важно: ID с
   `.conf`! без суффикса systemd-boot переменную не использует).
   `anos-update install --source http://10.0.2.2:8766` → «Кандидат v65
   подготовлен». После reboot kernel cmdline: `anos.generation=0c4fcc…` →
   PIN-гейт (`evidence/v65-candidate-pin-gate.png`).

3. **Подтверждение.** Ввёл PIN → AI Shell (`evidence/v65-confirmed-aishell.png`),
   подождал chat-ready. После system_reset kernel cmdline снова 0c4fcc…
   (теперь уже как default). Машинно: на ESP остался только `anos.conf` с
   generation 0c4fcc…, `anos-candidate.conf` удалён — `confirm-ready`
   сработал, слот подтверждён.

4. **Откат.** После подтверждения активен v65. Старый v64-слот (0faa…)
   пришлось удалить вручную — иначе 2.2 ГБ свободного не хватало на новый
   root. Создан v66 (manifest 66), `anos-update install` → candidate
   1efe28a… . После reboot cmdline 1efe28a… → PIN-гейт
   (`evidence/v66-one-shot-gate.png`); **PIN не вводил**, значит
   chat-ready/confirm не было. После system_reset cmdline вернулся к
   0c4fcc… (v65) — **one-shot consumed → откат на active работает**.

Вывод: на UEFI-установке подтверждение A/B и автоматический откат реально
работают (при условии корректно выставленного one-shot и места под кандидата).

Оставшиеся замечания:
- `_vfat_partitions` полагается на fstype из lsblk (udev). В normal boot
  udev есть и confirm сработал; в init=/bin/sh пришлось руками писать entry.
  Стоит добавить fallback `blkid -s TYPE` для раннего/инициализационного
  окружения.
- После confirm старый слот не удаляется автоматически → на 10.7 GiB
  следующий арм не помещается (пришлось удалить 0faa… вручную). Нужен
  автоматический GC старого слота после confirm либо больший минимум.
- `anos-update install` в init=/bin/sh: нужен `TMPDIR=/run` (root ro, /tmp
  нет) и предварительный `mount -o remount,rw /run/anos-firmware`.
- На реальном Acer обновление ещё не разворачивалось.
