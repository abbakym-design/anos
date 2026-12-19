# v78 — рекурсивный обход md126: настоящая причина «No usable partition found»

V77 diagnostics (ANOS-DIAG.TXT с ext4 carrier, 49 313 байт) показал:

- sda/sdb = 2×64 GB isw_raid_member;
- `md126 : active raid0 sda[1] sdb[0]`, 128041615360 bytes, /proc/mdstat OK;
- у md126 есть партиции md126p1..p6: 400M ntfs (recovery), 100M vfat (ESP),
  128M, **103.0 GiB ntfs (C:)**, 351M ntfs, 15.25 GiB ntfs recovery;
- md127 — inactive container-хвост (0 bytes).
- `sdc1` ESP установочной флешки оказался смонтирован `/run/anos-usb/vol-…`,
  а `sdc2` — `/run/anos-firmware`.

Причина: `targets()` и `_disk_parent()` смотрели только `children` первого
уровня.  md126p4 — это внук (sda → md126 → md126p4), поэтому его не видели,
хотя mdadm был ни при чём.  (v77 partx тоже был безвреден.)
v78: `_walk_blockdevices()` рекурсивно обходит дерево, `targets()` собирает
part-узлы на любой глубине, дедуплицирует по path (sda/sdb говорят один md126),
по-прежнему скрывая live-диск; `_disk_parent()` и поиск ESP в `install()`
используют того же родителя (md126 → vfat md126p2).
Unit-test: `test_recursive_md_partition_walk`.

v78 gen 72615dbb01df04ccf425f28f678004e55138c65c9c1e1ed545685b10e6a3d15f,
root 11759e4079590b9400ae967f4106881c3f8ece59af72a4a884effc0b8abd3835,
installer sha 54e4e76dbdfdc9a2b23047e5b4d058eee22295420abed4dd300d38cf5eb069ae.
Выбор в меню: строка **103.0 GiB ntfs** (C:) — не 400M/100M/351M/15.25G.
После `D` → C: → 12 GiB → SHRINK появится md126p7 ~12 GiB (no filesystem).
