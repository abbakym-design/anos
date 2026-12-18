# v70/v71 QEMU cycle (18.12.2026) — почти полный

- Установка v70: очистил NvVars на ESP установщика и target (оба хранили
  BootOrder), тогда OVMF загрузил v70 installer (gen 2054a5d2…). Мастер
  установил слот, `UEFI BootOrder: ANOS first.`; system_reset → PIN-гейт.
- `init=/bin/sh` (serial) + `export PATH=…:/usr/sbin:…` (важно!); сеть через
  virtio_net + ioctl; remount rw; `anos-update install --source …:8769`.
  v70 после PATH-экспорта сам создал `anos-candidate.conf` (v71, gen
  6f0c066d…) и `LoaderEntryOneShot` (с .conf) — blkid fallback + .conf fix
  работают без ручных действий.
- reboot → cmdline с 6f0c066d… → PIN → AI Shell. После паузы в entries:
  только `anos.conf` с 6f0c066d…, candidate удалён → confirm прошёл до конца
  (v70: set-oneshot "" вместо падавшего no-arg).
- После подтверждения при попытке снова загрузить init-shell OVMF снова
  оказался в UEFI Shell (BootOrder/NvVars опять потерян/не выбран). Поэтому
  автоудаление старого слота (`_remove_slot` v67) в этом прогоне НЕ
  подтверждено проверкой; и следующий цикл после v70 не выполнялся.
- Состояние target: активен v71 (6f0c…), loader с init=/bin/sh (для попытки
  проверки слотов).
