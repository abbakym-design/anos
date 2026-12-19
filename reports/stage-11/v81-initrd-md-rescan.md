# v81 — initrd не находил carrier UUID после mdadm (dracut emergency)

После v80 installation complete и выбора ANOS в F12: systemd-boot → kernel →
initrd → **dracut emergency** («Generating rdsosreport.txt», root account locked).
Причина: initrd `anos-attach-slot` после `mdadm --assemble` не заставлял
ядро пересканировать партиции md126.  В v77-78 это делал установщик
(`partx -a/-u`), но в initrd такого вызова не было; `/dev/disk/by-uuid/<carrier>`
(для md126p7) не появлялся → `udevadm wait` timeout → emergency.

v81: `image/dracut/91anos-slots/attach-root.sh` после mdadm для каждого
`/sys/block/md*` выполняет `/usr/bin/partx -a/-u` (partx добавлен в initrd,
/usr/bin/partx из root) и `blockdev --rereadpt`; затем
`udevadm trigger --action=change --subsystem-match=block` + settle.
Затем уже `udevadm wait /dev/disk/by-uuid/$carrier`.

Текущее состояние S5: ANOS установлен на md126p7; отдельный ESP ANOSESP —
md126p8; в F12 ANOS есть; после выбора — dracut emergency.  v81 устанавливать
заново НЕ через D/E: загрузка с v81 USB → в списке выбрать `7)` 12.0 GiB →
YES → PIN → ключ.  D и E уже не нужны (ESP ANOSESP существует и найдётся
по label). Это перезапишет p7 и положит новый initrd v81.

v81 gen 86d51bf8ab4853b392577502e58803cdf135e1ddc063d00b796f405edb3a2313,
root 6a18ec8115b9977f5039bcd6ec5b86e149704a46a36f2308c3eddbd3f0ed1f2c,
installer sha 9ef4ce2690e145d7d2bb2033c934b8760b2f5405b656f9f8b52a9e40a5504ce2.
