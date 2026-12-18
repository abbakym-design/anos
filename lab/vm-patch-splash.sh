#!/bin/sh
# Внесение раннего экрана сети (NF-1) в корень v10 (vdb).
# Запуск в гостевой VM; файлы передаются заранее в /tmp/anossplash.
set -eu
work=/var/tmp/anossplash
rm -rf "$work"; mkdir -p "$work/root"
dev=$(losetup --find --show --partscan /dev/vdb)
trap 'umount "$work/root" 2>/dev/null || true; losetup -d "$dev" 2>/dev/null || true' EXIT
mount -o rw,noload "$dev" "$work/root"
install -d "$work/root/opt/anos/splash" "$work/root/opt/anos/bin"
install -m 755 /tmp/anossplash/anos-net-splash.py "$work/root/opt/anos/bin/anos-net-splash.py"
install -m 644 /tmp/anossplash/splash-none.bmp /tmp/anossplash/splash-connected.bmp \
    "$work/root/opt/anos/splash/"
install -m 644 /tmp/anossplash/anos-net-splash.service \
    "$work/root/etc/systemd/system/anos-net-splash.service"
ln -sfn ../anos-net-splash.service \
    "$work/root/etc/systemd/system/multi-user.target.wants/anos-net-splash.service"
# Проверки
cmp "$work/root/opt/anos/bin/anos-net-splash.py" /tmp/anossplash/anos-net-splash.py
cmp "$work/root/opt/anos/splash/splash-none.bmp" /tmp/anossplash/splash-none.bmp
cmp "$work/root/opt/anos/splash/splash-connected.bmp" /tmp/anossplash/splash-connected.bmp
test -L "$work/root/etc/systemd/system/multi-user.target.wants/anos-net-splash.service"
ls -l "$work/root/opt/anos/bin/anos-net-splash.py" \
    "$work/root/opt/anos/splash/" "$work/root/etc/systemd/system/anos-net-splash.service"
sync
umount "$work/root"
losetup -d "$dev"
trap - EXIT
echo PATCHED-SPLASH
