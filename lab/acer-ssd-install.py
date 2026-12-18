"""One-time SSD installation for the tested Acer USB build. Run in a private mount namespace."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

usb = '/dev/sdb2'
ssd = '/dev/sda1'
carrier_id = '254066f1-5143-431e-8594-17f5b8fd6edd'
root_id = '9a8b04ea-585b-4b24-bce5-b7aaac6701e6'
stage = Path('/run/anos-ssd-stage')
original = 'd3518aaba63230ede6018dcfcf011d622fb8faa7767ba5842f2a53bf86f11856'
timeout20 = '097934a3d948ac9e86885093c050bd7d416dbba091a56b785a202ecf5e0fcc48'
boot = {
    'vmlinuz': '1d041a799fbe403db42d6f7f5b446bf8f8ae61266b7884690fab0d84dcb144b0',
    'initrd.img': 'b168ddb1aab4b60065b2fb72f01a853db7cd32288c405c1fc016860abd1a3a54',
}
size = 2594840576


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def output(*args):
    return sp.check_output(args, text=True).strip()


def run(*args):
    sp.run(args, check=True)


def field(dev, key):
    return output('blkid', '-p', '-s', key, '-o', 'value', dev)


def digest(path):
    require(path.is_file() and path.resolve() == path, 'Expected a regular file')
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def check_config(cfg, backup):
    require(digest(cfg) == timeout20 and digest(backup) == original, 'Unexpected GRUB config')


def copy_root(target):
    h = hashlib.sha256()
    with open(usb, 'rb', buffering=0) as source, target.open('xb') as dest:
        while chunk := source.read(4 * 1024 * 1024):
            h.update(chunk)
            dest.write(chunk)
        dest.flush()
        os.fsync(dest.fileno())
    require(target.stat().st_size == size and digest(target) == h.hexdigest(), 'Copy mismatch')
    print('USB copy verified', size, flush=True)
    run('e2fsck', '-fn', target)
    require(target.is_file() and not target.is_symlink() and target.stat().st_nlink == 1, 'Unsafe target')
    run('tune2fs', '-U', root_id, target)
    run('e2fsck', '-fn', target)
    require(field(target, 'UUID') == root_id, 'Unexpected ANOS image UUID')
    for path in ['/lib/systemd/systemd', '/opt/anos/voice']:
        require('Inode:' in output('debugfs', '-R', 'stat ' + path, target), 'Missing ' + path)
    print('New root SHA256', digest(target), flush=True)


def install(mountpoint):
    cfg = mountpoint / 'boot/grub/grub.cfg'
    backup = cfg.with_name('grub.cfg.before-anos')
    check_config(cfg, backup)
    final = mountpoint / 'ANOS'
    require(not os.path.lexists(final), 'ANOS already exists')
    require(shutil.disk_usage(mountpoint).free > size + 2**30, 'Insufficient space')
    for name in ['live/vmlinuz', 'live/initrd.img', 'boot/grub/i386-pc/search_fs_uuid.mod']:
        require((mountpoint / name).is_file(), 'Missing ' + name)
    menu = cfg.read_bytes().replace(b'set timeout=20\n', b'set timeout=20\nset timeout_style=menu\n')
    menu += f'''
menuentry "ANOS" {{
    insmod part_msdos
    insmod ext2
    search --no-floppy --fs-uuid --set=root {carrier_id}
    linux /ANOS/vmlinuz root=UUID={root_id} rootfstype=ext4 ro rootwait systemd.volatile=state console=tty0 quiet loglevel=3 mem=5916814K
    initrd /ANOS/initrd.img
}}
'''.encode()
    staging = Path(tempfile.mkdtemp(dir=mountpoint, prefix='.anos-stage-'))
    print('Staging ANOS', staging.name, flush=True)
    for name, expected in boot.items():
        shutil.copyfile(stage / name, staging / name)
        require(digest(staging / name) == expected, 'Boot files changed')
    copy_root(staging / 'root.ext4')
    check_config(cfg, backup)
    require(not os.path.lexists(final), 'Destination occupied')
    staging.rename(final)
    os.sync()
    with tempfile.NamedTemporaryFile(dir=cfg.parent, delete=False) as f:
        f.write(menu)
        f.flush()
        os.fchmod(f.fileno(), cfg.stat().st_mode & 0o777)
        os.fsync(f.fileno())
    check_config(cfg, backup)
    os.replace(f.name, cfg)
    os.sync()
    require(cfg.read_bytes() == menu and digest(backup) == original, 'GRUB verification failed')
    print('Installed menu SHA256', digest(cfg), flush=True)


os.umask(0o077)
require(os.uname().nodename == 'anos-acer' and os.geteuid() == 0, 'Wrong host')
require(os.readlink('/proc/self/ns/mnt') != os.readlink('/proc/1/ns/mnt'), 'Use unshare --mount')
require(output('findmnt', '-no', 'SOURCE', '/') == usb and
        'ro' in output('findmnt', '-no', 'OPTIONS', '/').split(','), 'Expected USB read-only root')
require(field(usb, 'UUID') == '90bcd7fe-0823-4a43-880e-d889d2555942' and
        int(output('blockdev', '--getsize64', usb)) == size, 'Wrong source')
require(field(ssd, 'UUID') == carrier_id and field(ssd, 'LABEL') == 'DSOS' and
        output('lsblk', '-no', 'PARTUUID', ssd) == '7e424997-01' and
        Path('/sys/block/sda/device/model').read_text().strip() == 'OCZ-VERTEX460A', 'Wrong disk')
require(not output('lsblk', '-no', 'MOUNTPOINTS', ssd), 'DSOS in use')
for name, expected in boot.items():
    require(digest(stage / name) == expected, 'Staged files differ from VM test')
with tempfile.TemporaryDirectory(dir='/run') as directory:
    run('mount', '-t', 'ext4', '-o', 'rw,noatime,nosuid,nodev,noexec', ssd, directory)
    try:
        require(output('findmnt', '-no', 'SOURCE', '-M', directory) == ssd, 'Unexpected mount')
        install(Path(directory))
    finally:
        run('umount', directory)
print('DSOS unmounted')
