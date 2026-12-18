# A/B update QEMU trial — 18.12.2026 (частичный прогон, target повреждён)

Цель: на установленной v62 (init=/bin/sh) сделать arm v63 → reboot → one-shot
→ confirm. Ниже — что реально получилось и где прогон остановлен.

## 1. OVMF BootOrder

После установок v58+ новая загрузка OVMF попадала в `UEFI Interactive
Shell`, а не в systemd-boot. Вручную `fs0:\efi\boot\bootx64.efi` работал →
система доходила до PIN-гейта. `bcfg boot dump`: порядок был
`UiApp, DVD, EFI Internal Shell, UEFI Misc Device, PXE` (Shell раньше
диска). После `bcfg boot mv 3 2` (Misc Device перед Shell) и reset/нового
QEMU авто-загрузка заработала (kernel → PIN-гейт). Вывод: нужно проверять/
править BootOrder (efibootmgr --create должен ставить ANOS первым и
сохраняться; в OVMF `-bios` NvVars лежит на ESP).

## 2. Root shell через init=/bin/sh

В loader entry (на ESP) добавлены `systemd.debug-shell=1 ip=dhcp init=/bin/sh`.
`systemd.debug-shell`/ctrl-alt-f9 не дал shell (переключение VT не сработало),
`init=/bin/sh` дал root shell на **serial ttyS0**; подключение через
`-serial unix:/tmp/anos-serial.sock`. В этом режиме:
- `/` ro; `/run` tmpfs 784M; `/run/anos-firmware` ro (нужен
  `mount -o remount,rw /run/anos-firmware`);
- `/tmp` нет → нужен `TMPDIR=/run` для python tempfile;
- нет `ip`; `virtio_net` не загружен: `modprobe virtio_net`, затем Python
  ioctl (SIOCSIFADDR/SIOCSIFNETMASK/SIOCGIFFLAGS; ВАЖНО: в ifreq после
  family 2 нулевых байта перед inet_aton) задал `10.0.2.15/24`;
  `urllib` до `http://10.0.2.2:8765` → HTTP 200.
- `grub-editenv` в v62 root НЕТ. Для теста создал shell-заглушку в
  `/run/bin/grub-editenv` (create/set) и `PATH=/run/bin:...`; иначе
  `firmware-package arm-delta` падает FileNotFoundError. В systemd-boot
  ветке он не нужен — **надо в коде сделать его необязательным** (v63 fix).

## 3. Arm v63

Сделан подписанный пакет v63 (manifest version 63, та же root-версия, пустая
дельта; подпись lab-ключом), HTTP-сервер 8765. Arm с заглушкой
`grub-editenv` прошёл:
`Кандидат v63 подготовлен. Перезагрузите устройство...` (84 c).
`boot.cfg`: active=b547… (v62), candidate=f44bffe5… (v63), roots равны
ba3a…; `slots/` содержит candidate; `os`/`systemd_boot_sync` должен был
получить `LoaderEntryOneShot` (переменная не проверена подробно).

## 4. Блокер: места на цели нет

При установке v62 без настройки: target 7.0 GiB: занято ~4.9G (root 2.9 +
vault 2.0), свободно 1.6G. Stage кандидата требует ещё ~2.9G →
`No space left on device`. Чтобы арм прошёл, временно перенёс
`vault.luks` (2 GiB) в tmpfs `/run/vaultstash` (2.2G) → стало 3.6G, arm
прошёл. Вернуть vault после арма НЕ удалось (кандидат занял место,
`mv` → ENOSPC), после чего был сделан reboot. Итог: целевой **vault
повреждён (частично записан)**, при загрузке кандидата, вероятно, PIN-гейт
не работает. Тестовый target требует переустановки v62.

Это также дефект продукта: установщик не проверяет достаточность места и
не предупреждает, что для A/B нужно ≈3G свободного (2 слота + vault +
запас) — требовать минимум ~9–10 GiB на раздел ANOS.

На этом прогон остановлен: подтверждение/rollback в реальном QEMU пока НЕ
доказаны. Unit-тесты 4/4 остаются; arm реально выполнен.
