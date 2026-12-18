#!/bin/sh
# Пробная загрузка v10 на Acer: arm-delta → grub default=3 → reboot.
# Запускать от root на Acer после окончания передачи пакета.
set -eu
pkg=/run/anos-firmware/v10pkg
tool=/opt/anos/bin/firmware-package
key=/etc/anos/firmware-release.pem
car=/run/anos-firmware

# 0) контроль пакета
"$tool" verify "$pkg" "$key"

# 1) слоты в чистоте: cancel незавершённых trial (безопасно, если их нет)
"$tool" cancel "$car" 2>/dev/null || true

# 2) кандидат v10 (полная копия; arm-delta от v9 невозможен: корни разных
#    поколений verity с разными salt — delta соберётся по блокам, но
#    блоков изменено мало; используем arm-delta для экономии записи)
"$tool" arm-delta "$car" "$pkg" "$key" || "$tool" arm "$car" "$pkg" "$key"

# 3) GRUB: временно default=3 (ANOS A/B Lab)
grub_cfg=$car/boot/grub/grub.cfg
cp "$grub_cfg" "$car/boot/grub/grub.cfg.before-v10"
sed -i 's/^set default=.*/set default=3/' "$grub_cfg"
grep -n '^set default' "$grub_cfg"
sync
echo ARMED_V10
