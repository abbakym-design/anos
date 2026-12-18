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

## Проверка автоудаления слота — подтверждена

После confirm (v71 активен) скрыл NvVars на target и запустил QEMU только с
target — загрузился init-shell v71. Вывод:
`ls /run/anos-firmware/ANOS/slots` → только `6f0c066d…` (v71), старый
`2054a5d2…` (v70) удалён; df: 11G, 4.9G занято, 5.1G свободно (было бы
2.2G без очистки). Автоудаление старого слота после confirm работает.

Попытка сразу же (без повторного скрытия NvVars) перезагрузить init-shell с
сетевым NIC снова дала UEFI Shell (`Shell>`) — BootOrder после первой
загрузки без NvVars не сохранился. Поэтому следующий арм v72 после очистки
практически не выполнен; по свободному месту (5.1G > ~2.9G) он должен
помещаться. Это артефакт OVMF-стенда (в реальном firmware есть BootOrder
NVRAM), но для чистого прогона нужно снова скрыть NvVars перед загрузкой.

## Следующий арм после очистки — успешен

После повторного скрытия NvVars target снова загрузился в init-shell v71
(промпт без перевода строки — проверка по хвосту «# »). Выполнил
`export PATH=…:/usr/sbin:…`, network ioctl, remount rw; затем
`anos-update install --source http://10.0.2.2:8770`:
«Кандидат v72 подготовлен … вернётся v71» (gen 0da2e863…).
В slots теперь v71 (6f0c…) + v72 (0da2…) + boot.cfg; df 7.8G занято,
2.2G свободно. В ESP появился `anos-candidate.conf` с 0da2…. Ручной
очистки старого слота не требовалось — свободные 5.1G после auto-cleanup
позволили собрать кандидата. Сделан reboot после этого? нет (остановились
на подготовленном кандидате v72).

## Попытка подтвердить v72 (неудачна из-за процедуры стенда)

После арма v72 мы проверили файлы, но остановили QEMU через monitor quit
без `sync`/`reboot`. При следующем запуске OVMF ушёл в UEFI Shell; kernel
cmdline не появлялся. Вероятная причина — EFI-переменная one-shot не была
сброшена на диск (NvVars) до выключения; также после неудачных манипуляций
с NvVars состояние BootOrder стенда сбито. Это не регрессия продукта: арм
v72 подтверждён, а подтверждение v71 (с `sync; reboot -f`) прошло.
Для повтора: скрыть NvVars (с правильными правами) чтобы вернуть init-shell,
сделать arm/candidate entry, затем ОБЯЗАТЕЛЬНО `sync; reboot -f` (не quit)
и пройти PIN.

## v72 confirm — подтверждён

После скрытия NvVars загрузился init-shell (v71, с init=/bin/sh), выставил
`bootctl set-oneshot anos-candidate.conf`, `sync; reboot -f` → cmdline
0da2e863… .
Первый раз после PIN система показала «Первый запуск» (без NIC: `-nic none`
→ ready=false → chat-ready нет). Повторил с `-nic user`: после PIN
авто-вход прошёл в AI Shell (скрин v72afterpin2.png), затем confirm:
`/Volumes/EFI/loader/entries` → только `anos.conf` с generation 0da2e863…
(candidate удалён). Цикл v70→v71→v72→confirm→auto-cleanup повторяется.
