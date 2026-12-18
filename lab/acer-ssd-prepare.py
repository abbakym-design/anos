"""Prepare the Acer-specific ANOS boot files and a disposable boot probe in RAM."""
import hashlib
import gzip
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

stage = Path('/run/anos-ssd-stage')
carrier = '254066f1-5143-431e-8594-17f5b8fd6edd'
root_id = '9a8b04ea-585b-4b24-bce5-b7aaac6701e6'


def run(*cmd, **kwargs):
    return sp.run(cmd, check=True, **kwargs)


def output(*cmd):
    return sp.check_output(cmd, text=True).strip()


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    dest.chmod(0o755)


assert os.uname().nodename == 'anos-acer' and os.geteuid() == 0
assert output('findmnt', '-no', 'SOURCE', '/') == '/dev/sdb2'
assert output('blkid', '-s', 'LABEL', '-o', 'value', '/dev/sdb1') == 'ANOS_LEGACY'
assert output('blkid', '-s', 'UUID', '-o', 'value', '/dev/sda1') == carrier
assert output('uname', '-r') == '6.12.121+deb13-amd64'
stage.mkdir(mode=0o700)
with tempfile.TemporaryDirectory(dir=stage) as media:
    run('mount', '-t', 'iso9660', '-o', 'ro,nosuid,nodev,noexec', '/dev/sdb1', media)
    try:
        for name in ['vmlinuz', 'initrd.img']:
            shutil.copyfile(Path(media) / name, stage / name)
    finally:
        run('umount', media)

# Append an initrd-only service. The original USB boot files remain unchanged.
extra = stage / 'extra'
units = extra / 'etc/systemd/system'
wants = units / 'initrd.target.wants'
wants.mkdir(parents=True)
device = output('systemd-escape', '-p', '--suffix=device', '/dev/disk/by-uuid/' + carrier)
(units / 'anos-root.service').write_text(f"""[Unit]
Description=Attach ANOS SSD root image
DefaultDependencies=no
Requires={device}
After={device} systemd-udevd.service
Before=initrd-root-device.target
ConditionPathExists=/etc/initrd-release

[Service]
Type=oneshot
ExecStart=/usr/bin/sh /etc/anos-attach-root
TimeoutStartSec=25
RemainAfterExit=yes
""")
(wants / 'anos-root.service').symlink_to('../anos-root.service')
(extra / 'etc/anos-attach-root').write_text(f"""set -eu
/usr/sbin/modprobe loop
mkdir -p /run/anos-media
mount -t ext4 -o ro,noload,nodev,nosuid,noexec /dev/disk/by-uuid/{carrier} /run/anos-media
file=/run/anos-media/ANOS/root.ext4
test -f "$file" && test ! -L "$file" && test ! -L /run/anos-media/ANOS || exit 1
test "$(/usr/sbin/blkid -p -s UUID -o value "$file")" = "{root_id}"
loop=$(/usr/sbin/losetup --find --show --read-only "$file")
# The loop holds an open reference. Detach the carrier from the namespace.
umount -l /run/anos-media
echo "ANOS SSD root attached at $loop"
""")
members = ['.'] + [str(p.relative_to(extra)) for p in sorted(extra.rglob('*'))]
with (stage / 'initrd.img').open('ab') as archive:
    payload = run('cpio', '--quiet', '-o', '-H', 'newc', cwd=extra, input=('\n'.join(members) + '\n').encode(), stdout=sp.PIPE).stdout
    archive.write(gzip.compress(payload, mtime=0))

# The probe contains only a shell, its two libraries and a marker. These
# synthetic filesystems are never attached to the physical computer.
probe = stage / 'probe'
copy('/usr/bin/dash', probe / 'bin/sh')
for lib in ['lib/x86_64-linux-gnu/libc.so.6', 'lib64/ld-linux-x86-64.so.2']:
    copy('/' + lib, probe / lib)
for d in ['dev', 'proc', 'sys', 'run', 'etc', 'usr', 'sbin', 'var']:
    (probe / d).mkdir()
(probe / 'etc/os-release').write_text('ID=anos-boot-probe\n')
(probe / 'sbin/init').write_text("""#!/bin/sh
echo ANOS_PROBE_SWITCH_ROOT_OK >/dev/console
while read -r dev dir type flags rest; do
    if [ "$dir" = / ]; then echo "ANOS_PROBE_ROOT $dev $type $flags" >/dev/console; fi
done </proc/mounts
exec /bin/sh </dev/console >/dev/console 2>&1
""")
(probe / 'sbin/init').chmod(0o755)
outer = stage / 'mock/ANOS'
outer.mkdir(parents=True)
for dest, tree, uuid, size in [(outer / 'root.ext4', probe, root_id, '20M'),
                               (stage / 'probe.ext4', outer.parent, carrier, '48M')]:
    run('mkfs.ext4', '-q', '-U', uuid, '-d', tree, str(dest), size)
for name in ['vmlinuz', 'initrd.img', 'probe.ext4']:
    print(name, hashlib.sha256((stage / name).read_bytes()).hexdigest())
