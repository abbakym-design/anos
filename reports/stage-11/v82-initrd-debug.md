# v82 — udev rules mdadm в initrd + диагностика при отсутствии carrier

После v81 переустановки S5 снова ушёл в dracut emergency.  В F12 видны две
записи ANOS — дубликаты от повторных установок (efibootmgr --create каждый
раз добавляет новую; обе смотрят на p8).  Это не причина emergency.

v82 изменения:
- в initrd добавлены /usr/lib/udev/rules.d/{01,63,64,69}-md*.rules (mdadm
  был, но правил сборки в initrd не было; live-root их имел).
- attach-root.sh: если `udevadm wait ... /dev/disk/by-uuid/$carrier` не
  дождался, выводит на /dev/console (очистив экран): /proc/mdstat,
  ls -l /dev/md*, ls /dev/disk/by-uuid, /proc/partitions и спит 600 с,
  чтобы успеть сфотографировать.  Если v81 fix сработал, этого не увидим.
v82: gen c3bd8f1ed34333085062b4989285fa2a371f4214f6b241cf00052200a2f16944,
root f0ee9fa51e31d4d755b72da78152ce42a5e6a599d299488f13c493f64d2fb656,
installer sha ee458bcfa3abad72d2ea5b5a7d0ea05ee288b2b72c9b3997b9815af7c6068976.

Следующий шаг: v82 USB → установка на `7) md126p7` (без D/E) → reboot →
F12 → выбрать любую из двух ANOS (дубликаты).  Если снова emergency — фото
нового диагностического экрана.
