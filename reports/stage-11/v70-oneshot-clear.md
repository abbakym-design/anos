# v70: очистка one-shot, PATH-наблюдение, manifest-version fix

- Найдено в QEMU: `bootctl set-oneshot` без аргумента завершается ошибкой
  `Too few arguments`. Из-за этого `systemd_boot_sync` в confirm/cancel
  выбрасывал ValueError ПОСЛЕ записи boot.cfg/loader entries — состояние
  успевало измениться, но service confirm-ready считался упавшим.
  Исправлено: `bootctl set-oneshot ""` — очищает LoaderEntryOneShot (проверено
  в init-shell: variable исчезает, rc=0). Unit-тест обновлён.
- Наблюдение: в init=/bin/sh переменная PATH не экспортирована → python
  subprocess не видит /usr/sbin/blkid (и другие /usr/sbin команды), хотя в
  shell они есть. `export PATH=…:/usr/sbin:…` решает; blkid-fallback v67/68
  тогда работает (после export PATH arm v69 сам записал
  anos-candidate.conf и LoaderEntryOneShot с .conf).
- В build-v67/v68 по ошибке манифест имел version=64 (заменяли строку v64, но
  не числовой аргумент). У v70 manifest version 70; build-v70 исправлен.
- v70: gen 2054a5d2525313de6f4706a6c712f32abdcc61888fc04ed20e85180422839ac5,
  root e15f38db6d890074cb7a9c78191cb74f88763e077c6341740344658e0e89fae0.
- QEMU-цикл именно v70 после фикса not run yet.
