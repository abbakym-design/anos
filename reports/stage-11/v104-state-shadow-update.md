# v104 — устранение state-shadow updater и очистка ESP

## Инцидент

После публикации v103 обновление S5 (v100) падало:
`anos-update: firmware-package вернул 1`. Первый этап (arm-delta по дельте
v102→v103) не совпадал с v100, а fallback в v100 не срабатывал. Причина:
в state-upper `/opt/anos/bin/` лежали старые `anos-update.py` (v99, 12809 Б) и
`firmware-package` (20.12), которые перекрывали новые файлы root v100
(13618 Б). Поэтому v100 фактически запускала updater без fallback.

Обнаружено через SSH root (доступ включён через чат S5); `/opt` overlay: `upperdir=/run/anos-firmware/ANOS/state/layers/opt/upper`.

## Разблокировка S5

1. Удалили `state/layers/opt/upper/anos/bin/` (с резервной копией), но до
   перезагрузки overlay показывал старый inode; после reboot и PIN lower v100
   стал виден: `/opt/anos/bin/anos-update.py` 13618 Б, grep `root.ext4.zst` = 2.
2. Сгенерировали дельту **v100→v103** (`lab/make-root-delta.py`, 630 КБ) и
   отдали её локальным HTTP с Mac. v100 `anos-update install --source` взял
   дельту; snapshot и stage прошли, кандидат v103 вооружён.
3. После reboot/PIN v103 подтвердился: `activeVersion 103`, candidate null.
   Это была штатная ветка v103 channel.json (у v103 код уже pointer-aware).

## Исправления в v104

- `anos-state.apply()` до mount overlay удаляет state-upper `/opt/anos/bin`
  (системные скрипты, не пользовательские данные). Это предотвращает повторный
  shadow старым updater'ом.
- `systemd_boot_sync` удаляет старые поколения `/boot/efi/ANOS/<hash>`;
  остаются active и candidate. На S5 ESP: 13 поколений, 605 МБ из 1 ГБ.
- v100+ fallback удаляет `root.ext4.zst` после распаковки: иначе на carrier
  6,2 ГБ не хватало (~6,9 ГБ пика) на staging.
- Ошибка `firmware-package вернул 1` теперь содержит последнюю строку stderr.

## v104 выпуск и S5

- actual-package smoke 51749239699 (manifest sha `6d868fe6…`) → gate PASS →
  canary/stable, immutable `anos-update-v104`, installer v104.
- На S5 v103 при `anos-update check` увидел v104; install взял дельту
  v103→v104; candidate `6d868fe6…` вооружён. После PIN S5 подтвердила v104:
  `activeVersion: 104`, candidate null, `Confirmed ANOS firmware 6d868fe6…`.
- ESP после v104: вместо 13 поколений (581 МБ, 605 МБ занято) — один
  active‑каталог v104 (49 МБ); с учётом старых общих vmlinuz/initrd занято
  122 МБ, свободно 901 МБ. State‑upper `/opt/anos/bin` пуст.
