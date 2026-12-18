"""Install a separate developer entry on the Acer from independent ANOS USB.
The tested gzip archive is supplied as a base64 argument. No credentials here.
"""
import base64
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess as sp
import sys
import tempfile

def check(ok, message):
    if not ok:
        raise SystemExit(message)

def out(*cmd):
    return sp.check_output(cmd, text=True).strip()

def run(*cmd):
    sp.run(cmd, check=True)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify(path, expected):
    check(path.is_file() and path.resolve() == path, 'Unsafe path')
    with path.open('rb') as f:
        check(hashlib.file_digest(f, 'sha256').hexdigest() == expected, 'Unexpected file ' + path.name)

def new_menu(data):
    prefix, boot = data.split(b'menuentry "ANOS" {')
    check(b'set timeout=20\n' in prefix and b'set default=0\n' in prefix, 'GRUB settings')
    check(boot.count(b'initrd /ANOS/initrd.img') == 1, 'Unexpected ANOS stanza')
    return (prefix + b'menuentry "ANOS Lab" {' +
            boot.replace(b'initrd /ANOS/initrd.img', b'initrd /ANOS/lab/initrd.img').rstrip() +
            b'\n\nmenuentry "ANOS" {' + boot)

oldhash = 'bb294aa994b334e0b70d03404482aa38ca3ea2591194cc8609abdfb07268f69b'
newinit = '5079567203c8861db29ba6328e25e2d37c50582c9d98dc7b5970046eb1eec55d'
basehash = '4943a832a2c2c48ec98287623eaeabc89bbb89075a40cfddc9b171c1fe3a3b51'
ssd = '/dev/sda1'

def install(disk, ro, tail):
    base = disk / 'ANOS'
    grub = disk / 'boot/grub/grub.cfg'
    backup = grub.with_name('grub.cfg.before-lab')
    lab = base / 'lab'
    verify(grub, oldhash)
    check(not os.path.lexists(backup) and not os.path.lexists(lab), 'Existing lab entry')
    check(shutil.disk_usage(disk).free > 3 * 2**30, 'Insufficient free space')
    verify(base/'vmlinuz','1d041a799fbe403db42d6f7f5b446bf8f8ae61266b7884690fab0d84dcb144b0')
    verify(base/'initrd.img','b168ddb1aab4b60065b2fb72f01a853db7cd32288c405c1fc016860abd1a3a54')
    payload = (base/'initrd.img').read_bytes() + tail
    check(sha(payload) == newinit, 'Initrd does not match the two-boot test')
    menu = new_menu(grub.read_bytes())
    print('Verifying SSD root', flush=True)
    verify(base/'root.ext4',basehash)
    stage = Path(tempfile.mkdtemp(dir=base, prefix='.dev-'))
    (stage/'network').mkdir(mode=0o700)
    (stage/'initrd.img').write_bytes(payload)
    verify(stage/'initrd.img',newinit)
    print('Copying verified application tree',flush=True)
    run('mount','-t','ext4','-o','loop,ro,noload,nosuid,nodev,noexec',base/'root.ext4',ro)
    try:
        check((ro/'etc/NetworkManager/system-connections').is_dir(), 'Missing NM target')
        run('cp','-a',ro/'opt/anos',stage/'opt')
        check((stage/'opt/electron/electron').is_file(), 'Missing Electron')
        for path in (ro/'opt/anos').rglob('*'):
            copy = stage/'opt'/path.relative_to(ro/'opt/anos')
            if path.is_symlink():
                check(copy.is_symlink() and os.readlink(path)==os.readlink(copy), 'Symlink mismatch')
            elif path.is_file():
                run('cmp','-s',path,copy)
            else:
                check(copy.is_dir(), 'Missing directory')
    finally:
        run('umount',ro)
    os.sync()
    verify(grub,oldhash)
    with tempfile.NamedTemporaryFile(dir=grub.parent,delete=False) as f:
        f.write(menu)
        f.flush()
        os.fchmod(f.fileno(),stat.S_IMODE(grub.stat().st_mode))
        os.fsync(f.fileno())
    check(not os.path.lexists(lab), 'Destination occupied')
    stage.rename(lab)
    os.link(grub,backup)
    os.sync()
    verify(backup,oldhash)
    os.replace(f.name,grub)
    os.sync()
    verify(grub,sha(menu))
    print('GRUB',sha(menu),'lab',newinit,flush=True)

if __name__ == '__main__':
    os.umask(0o077)
    check(os.geteuid()==0 and os.uname().nodename=='anos-acer', 'Unexpected host')
    check(os.readlink('/proc/self/ns/mnt')!=os.readlink('/proc/1/ns/mnt'), 'Need private namespace')
    check(out('findmnt','-no','SOURCE','/')=='/dev/sdb2' and
          out('blkid','-p','-s','UUID','-o','value','/dev/sdb2')=='90bcd7fe-0823-4a43-880e-d889d2555942',
          'Boot the original USB first')
    check(out('lsblk','-no','PARTUUID',ssd)=='7e424997-01' and
          out('blkid','-p','-s','UUID','-o','value',ssd)=='254066f1-5143-431e-8594-17f5b8fd6edd'
          and out('lsblk','-no','LABEL',ssd)=='DSOS', 'Wrong carrier')
    check(not out('lsblk','-no','MOUNTPOINTS',ssd) and not Path('/proc/fs/ext4/sda1').exists(), 'Carrier busy')
    check(shutil.which('cmp'), 'Need cmp')
    tail = base64.b64decode(sys.argv[1],validate=True)
    check(sha(tail)=='09e185303cab1948c3ccfd3bb87dafd3d084e32f2bceae0c5dcd2d4cfd95d061','Wrong extension')
    with tempfile.TemporaryDirectory(dir='/run') as disk, tempfile.TemporaryDirectory(dir='/run') as ro:
        run('mount','-t','ext4','-o','rw,noatime,nodev,nosuid,noexec',ssd,disk)
        try:
            install(Path(disk),Path(ro),tail)
        finally:
            run('umount',disk)
    print('DSOS unmounted')
