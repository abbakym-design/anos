# v77: partx-rescan md + diagnose log-write failure + carrier fallback

Что показала диагностика S5 (v75): физические диски sda/sdb — два LITEONIT
64GB, Intel RST 11.5.0.1582.  mdadm уже создал container `/dev/md/imsm0` и
пишет `member /md127/0 ... is already assembled` → активный md-массив уже
существует (is_member_busy находит его в mdstat).  Но `targets()`/lsblk
не увидел его разделы → вероятно, не выполнено сканирование партиций md.
v77: `assemble_raids()` после mdadm+udev для каждого `/sys/block/md*` делает
`partx -a` and `partx -u`.

На v76 пользователь увидел «Could not write diagnostics to the live USB ESP»:
файл ANOS-DIAG.TXT на ESP (лежащем на Mac) отсутствует.  ESP при этом на Mac
не монтировался Disk Arbitration, но fsck_msdos said exit 0, а байт-копия ESP
смонтировалась нормально.  v77:
- `_save_diag_to_live_esp()` возвращает причину (нет source / нет vfat sibling
  / mount rc + stderr / write error) — она печатается на экране;
- fallback: remount /run/anos-firmware rw и записать `/run/anos-firmware/ANOS-DIAG.TXT`
  (ext4 carrier; на Mac читаем через копию раздела + debugfs);
- QEMU no-target прогон v77 снова успешно пишет ANOS-DIAG.TXT на vda1.

v77: gen f9c67ee49bab7735c39145b5f5c271f03a712769e9af416fe95af50c5dd1d98a,
root 2b584c34b0c3afb263254072ff92b63201302bb470453203ade760bb76259e0f,
installer sha e191efe234783bdff770d269b5c91a991fa705fe4e26dd388f1fc58ce4d6201a.
