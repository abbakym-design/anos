#!/usr/bin/env python3
"""Create a QEMU target with v91 installed (known test PIN) for OTA smoke tests.
Run as root on the VDS host."""
import os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

REPO = Path('/home/pavel/anos-ci/repo')
BASE = Path('/home/pavel/anos-ci/base')
PUB = Path('/home/pavel/anos-ci/keys/test-public.pem')
EFI = Path('/home/pavel/anos-ci/efi/systemd-bootx64.efi')
PIN = '1234567890'
WORK = Path('/home/pavel/anos-ci/work')
OUT = WORK / 'target-v91-test.img'
PKG = WORK / 'pkg-test-v91'

def run(cmd, **kw):
    print('+', ' '.join(map(str, cmd)), flush=True)
    return subprocess.run(cmd, check=True, **kw)

def main():
    WORK.mkdir(parents=True, exist_ok=True)
    assert (PKG/'manifest.json').is_file()
    if OUT.exists(): OUT.unlink()
    run(['truncate','-s','12G',str(OUT)])
    run(['parted','-s',str(OUT),'mklabel','gpt',
         'mkpart','ESP','fat32','1MiB','513MiB','set','1','esp','on',
         'mkpart','ANOS','ext4','513MiB','100%'])
    dev = run(['losetup','--find','--show','--partscan',str(OUT)], capture_output=True, text=True).stdout.strip()
    print('loop', dev, flush=True)
    time.sleep(1)
    p1, p2 = dev+'p1', dev+'p2'
    try:
        run(['mkfs.vfat','-F','32','-n','ANOSESP',p1])
        run(['mkfs.ext4','-q','-F','-L','ANOS',p2])
        uuid = run(['blkid','-o','value','-s','UUID',p2], capture_output=True, text=True).stdout.strip()
        print('carrier uuid', uuid)
        with tempfile.TemporaryDirectory(dir=str(WORK)) as td:
            ep, cp = Path(td)/'esp', Path(td)/'carrier'
            ep.mkdir(); cp.mkdir()
            run(['mount',p1,str(ep)]); run(['mount',p2,str(cp)])
            try:
                (cp/'ANOS/slots').mkdir(parents=True, exist_ok=True)
                (cp/'ANOS/session-vault').mkdir(parents=True, exist_ok=True)
                run([sys.executable, str(REPO/'image/firmware-package.py'), 'initialize',
                     str(cp), str(PKG), str(PUB)])
                bc = (cp/'ANOS/slots/boot.cfg').read_text()
                active = re.search(r'^# active=([a-f0-9]{64})$', bc, re.M).group(1)
                root = re.search(r'^# active_root=([a-f0-9]{64})$', bc, re.M).group(1)
                print('active', active, 'root', root, flush=True)
                # known-PIN vault
                code = ("import runpy; from pathlib import Path; "
                        "m=runpy.run_path(%r); m['create_vault'](Path(%r), %r, None)" %
                        (str(REPO/'image/anos-installer.py'), str(cp), PIN))
                run([sys.executable, '-c', code])
                # systemd-boot files + entries (firmware-package cannot see host cmdline)
                (ep/'EFI/BOOT').mkdir(parents=True, exist_ok=True)
                shutil.copyfile(EFI, ep/'EFI/BOOT/BOOTX64.EFI')
                ld = ep/'ANOS'/active; ld.mkdir(parents=True, exist_ok=True)
                for n in ('vmlinuz','initrd.img'):
                    shutil.copyfile(cp/'ANOS/slots'/active/n, ld/n)
                (ep/'loader/entries').mkdir(parents=True, exist_ok=True)
                (ep/'loader/loader.conf').write_text('default anos\ntimeout 0\n')
                opts = ('ro systemd.volatile=state root=/dev/mapper/anos-root '
                        'anos.generation=%s anos.firmware=1 anos.carrier=%s '
                        'anos.root_sha256=%s console=tty0 console=ttyS0,115200 '
                        'systemd.journald.forward_to_console=1' % (active, uuid, root))
                (ep/'loader/entries/anos.conf').write_text(
                    'title ANOS\nlinux /ANOS/%s/vmlinuz\ninitrd /ANOS/%s/initrd.img\noptions %s\n' %
                    (active, active, opts))
                print('entry written for', active, flush=True)
            finally:
                run(['umount',str(ep)]); run(['umount',str(cp)])
    finally:
        run(['losetup','-d',dev])
    print('TARGET_READY', OUT)

if __name__ == '__main__':
    main()
