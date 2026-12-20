# Первое реальное OTA-обновление S5: v88 → v89 (20.12.2026)

- `anos-update check --source http://192.168.50.138:8777` → «Доступно v89».
- `anos-update install --source` скачал v89 (manifest, sig, vmlinuz, initrd, delta),
  проверил подпись и применил delta → кандидат 15e87… (первая попытка).
- Ребут → dracut emergency. Причина (найдено по скриншоту и разбору):
  systemd-boot entry кандидата ссылался на общий `/ANOS/initrd.img` от v88
  (descriptor verity = old root), хотя cmdline уже v89 → `anos-attach-slot`
  падал на `test "$payload" = "$root_hash"`. Корень v89 валиден (вручную
  dm-verity + mount).
- Дополнительно: `_vfat_partitions()` смотрел только прямых детей lsblk и не
  видел md126p8 (sda→md126→md126p8) — исправлен рекурсивный обход (как v78).
  Без этого `systemd_boot_sync` вообще не находил ESP.
- Исправлено в `firmware-package.systemd_boot_sync`: копирует vmlinuz/initrd
  каждой генерации в `/ANOS/<generation>/` на ESP и ссылается на них.
  Кандидат v89 пересобран: generation 313e1259…, root 8373b694….
- На живой v88 применили эти правки (state-слой), cancel + install --source →
  новый кандидат 313e…; проверили candidate entry на per-generation initrd и
  LoaderEntryOneShot. Ребут → PIN → v89 → chat-ready →
  `anos-slot-confirm`: «Confirmed ANOS firmware 313e…».
- Итог: active=313e… (version 89), candidate=null, слот v88 удалён, в ESP
  остался только `anos.conf` (v89); vpn.json/provider.json во vault
  сохранились, hiddify-core запущен.
- GitHub: release `anos-updates` (prerelease) → assets manifest.json,
  manifest.sig, vmlinuz, initrd.img, root.delta.gz; URL
  https://github.com/abbakym-design/anos/releases/download/anos-updates
  (главные страницы сначала 404 после создания, через ~30 c 200).
  В `/etc/anos/update.json` (state-слой) прописан этот URL; `anos-update
  check` → «ANOS: обновлений нет (v89)». TLS теперь проверяется штатно
  (убран CERT_NONE); staging во временный каталог на CARRIER (не /run).
