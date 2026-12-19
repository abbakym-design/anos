# v74 — Intel IMSM RAID 0 support (Aspire S5)

Симптом на v73: установщик стартует, но выводит «No usable partition found»;
`D` → «No unmounted NTFS partitions found». В BIOS S5 SATA Mode = **RAID**.
S5 держит два SSD в Intel RAID0 (IMSM), и Linux без сборки массива не видит
виртуальный диск (Windows видит его через Intel RST driver).

Решение v74:
- в root и initrd добавлены `mdadm 4.4` + `mdmon` и udev rules mdadm
  (/usr/lib/udev/rules.d/{01,63,64,69}-md-*), из Debian trixie;
- `image/anos-installer.py`: `assemble_raids()` в начале `main()` —
  `/usr/sbin/mdadm --assemble --scan --run`, затем `udevadm settle --timeout=20`
  (подавляет «no arrays found»);
- `image/dracut/91anos-slots/attach-root.sh` (в initrd):
  до `udevadm wait ... /dev/disk/by-uuid/$carrier` выполняет
  `mdadm --assemble --scan --run` + `udevadm settle`; для обычных дисков no-op.
- /usr/lib/udev/rules.d mdadm rules также добавлены в root (установленная
  система будет их иметь).

Проверено в QEMU init-shell v74: `mdadm - v4.4` запускается, `mdmon` есть,
`assemble_raids()` выполняется без ошибок на машине без RAID (no arrays).
Unit-тест disk tools 3/3. **На реальном Intel IMSM массиве ещё не проверено.**
Образ v74: gen 72e95a7beb2fcad5d84287190a63901a0449e854c5f385d96e9dde24d12447a6,
root 453732ecc74200b3b4cfd4d30ddac1ef53cfb95154446d9d2c5060a47417ab47,
initrd 9bbd8549596fa092a6f48214c32006fb2d3e27d8ae2d954aa53fa7979c2ed70f.
`image/out/anos-installer-v74.img` sha256: bb815205322114a9d69168993bc5994d032fdfbcaa2f342936a05abbfb5154ac.

ВАЖНО: SATA Mode оставить RAID. Переключение в AHCI разделит RAID0 — Windows
и данные станут недоступны; это не путь для dual-boot.
