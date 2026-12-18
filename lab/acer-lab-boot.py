"""Generate an initrd extension and a non-secret synthetic test fixture on Acer."""
from pathlib import Path
import gzip
import hashlib
import shutil
import subprocess as sp
import tempfile

stage = Path('/run/anos-lab-build')
carrier = '254066f1-5143-431e-8594-17f5b8fd6edd'
root_id = '9a8b04ea-585b-4b24-bce5-b7aaac6701e6'
stage.mkdir(mode=0o700, exist_ok=True)
with tempfile.TemporaryDirectory(dir=stage) as d:
    extra = Path(d)
    units = extra / 'etc/systemd/system'
    wants = units / 'initrd.target.wants'
    wants.mkdir(parents=True)
    (extra / 'etc/anos-attach-root').write_text(f"""set -eu
umask 077
/usr/sbin/modprobe loop
mkdir -p /run/anos-private/media
mount -t ext4 -o rw,nosuid,nodev,noexec,noatime /dev/disk/by-uuid/{carrier} /run/anos-private/media
base=/run/anos-private/media/ANOS
file=$base/root.ext4
test -f "$file" && test ! -L "$file" && test ! -L "$base" || exit 1
test "$(/usr/sbin/blkid -p -s UUID -o value "$file")" = "{root_id}"
loop=$(/usr/sbin/losetup --find --show --read-only "$file")
echo "ANOS lab read-only root attached at $loop"
""")
    (units / 'anos-lab-bind.service').write_text("""[Unit]
Description=Bind ANOS development files
DefaultDependencies=no
After=sysroot.mount anos-root.service
Requires=sysroot.mount anos-root.service
Before=initrd.target initrd-cleanup.service
ConditionPathExists=/etc/initrd-release

[Service]
Type=oneshot
ExecStart=/usr/bin/sh /etc/anos-lab-bind
RemainAfterExit=yes
""")
    (wants / 'anos-lab-bind.service').symlink_to('../anos-lab-bind.service')
    (extra / 'etc/anos-lab-bind').write_text("""set -eu
lab=/run/anos-private/media/ANOS/lab
work=/sysroot/opt/anos
net=/sysroot/etc/NetworkManager/system-connections
for dir in "$lab" "$lab/opt" "$lab/network" "$work" "$net"; do
    test -d "$dir" && test ! -L "$dir" || exit 1
done
mount --bind "$lab/opt" "$work"
mount -o remount,bind,rw,nosuid,nodev,exec "$work"
mount --bind "$lab/network" "$net"
mount -o remount,bind,rw,nosuid,nodev,noexec "$net"
echo 'ANOS lab mounts ready'
""")
    files = ['.'] + [str(p.relative_to(extra)) for p in sorted(extra.rglob('*'))]
    payload = sp.check_output(['cpio','--quiet','-o','-H','newc'], cwd=extra,
                              input=('\n'.join(files)+'\n').encode())
    (stage / 'lab.cpio.gz').write_bytes(gzip.compress(payload, mtime=0))

# No real system image, credential or profile is used for the test.
with tempfile.TemporaryDirectory(dir=stage) as d:
    root = Path(d) / 'root'
    outer = Path(d) / 'outer'
    for name in ['dev','proc','sys','run','etc/NetworkManager/system-connections','usr',
                 'sbin','var','opt/anos','bin','lib/x86_64-linux-gnu','lib64']:
        (root / name).mkdir(parents=True, exist_ok=True)
    shutil.copy('/usr/bin/dash', root / 'bin/sh')
    for lib in ['lib/x86_64-linux-gnu/libc.so.6','lib64/ld-linux-x86-64.so.2']:
        shutil.copy('/'+lib, root / lib)
    (root/'etc/os-release').write_text('ID=anos-lab-probe\n')
    init = root / 'sbin/init'
    init.write_text("""#!/bin/sh
exec >/dev/console 2>&1
set -e
while read -r dev dir type flags rest; do
    case "$dir" in
      /|/opt/anos|/etc/NetworkManager/system-connections|/run/anos-private/media)
        echo "ANOS_MOUNT $dev $dir $type $flags";;
    esac
done </proc/mounts
[ -x /opt/anos/test ] && [ -f /etc/NetworkManager/system-connections/mock ] || exit 2
/opt/anos/test
if [ -f /opt/anos/check ]; then
    [ -f /etc/NetworkManager/system-connections/check ] || exit 3
    echo ANOS_PERSIST_OK
else
    echo 1 > /opt/anos/check
    echo 1 > /etc/NetworkManager/system-connections/check
    echo ANOS_WRITE_OK
fi
echo ANOS_PROBE_ROOT_OK
exec /bin/sh </dev/console
""")
    init.chmod(0o755)
    lab = outer/'ANOS/lab'
    for name in ['opt','network']:
        (lab / name).mkdir(parents=True)
    (lab/'opt/test').write_text('#!/bin/sh\necho ANOS_EXEC_OK\n')
    (lab/'opt/test').chmod(0o755)
    (lab/'network/mock').touch()
    target = Path(d)/'lab-probe.ext4'
    for dest, tree, uuid, size in [(outer/'ANOS/root.ext4',root,root_id,'16M'),
                                  (target,outer,carrier,'36M')]:
        sp.run(['mkfs.ext4','-q','-U',uuid,'-d',tree,str(dest),size],check=True)
    target.replace(stage/'lab-probe.ext4')
for name in ['lab.cpio.gz','lab-probe.ext4']:
    print(name,hashlib.sha256((stage/name).read_bytes()).hexdigest())
