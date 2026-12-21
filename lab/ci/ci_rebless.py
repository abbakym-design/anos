#!/usr/bin/env python3
import os, sys, shutil, subprocess, hashlib, tempfile
from pathlib import Path
REPO=Path('/home/pavel/anos-ci/repo'); BASE=Path('/home/pavel/anos-ci/base'); WORK=Path('/home/pavel/anos-ci/work')
SALT='7cf8218aea3fc62ae0f958a0b1ef37fed449e1dc5ba868db316895d3b1495e8e'; PLAIN=3026444288
PUB=Path('/home/pavel/anos-ci/keys/test-public.pem'); PRIV=Path('/home/pavel/anos-ci/keys/test-private.pem')
def run(c,**kw): print('+',' '.join(map(str,c)),flush=True); return subprocess.run(c,check=True,**kw)
def rebless(version):
    src=Path('/home/pavel/anos-ci/work/pkg-v91') if version==91 else Path('/home/pavel/anos-ci/repo/image/out/anos-acer-ab-v92')
    out=WORK/('pkg-test-v%d'%version); out.mkdir(parents=True,exist_ok=True)
    plain=out/'plain.ext4'
    with open(src/'root.ext4' if version!=91 else BASE/'v91-root.ext4','rb') as f, open(plain,'wb') as g: g.write(f.read(PLAIN))
    run(['/usr/sbin/debugfs','-w','-R','rm /etc/anos/firmware-release.pem',str(plain)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    run(['/usr/sbin/debugfs','-w','-R',f'write {PUB} /etc/anos/firmware-release.pem',str(plain)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    run(['/usr/sbin/debugfs','-w','-R','set_inode_field /etc/anos/firmware-release.pem mode 0100644',str(plain)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    run(['/usr/sbin/e2fsck','-fn',str(plain)],stdout=subprocess.DEVNULL)
    t=run([sys.executable,str(REPO/'lab/verity-tree-native.py'),str(plain),str(out/'tree.bin'),SALT],capture_output=True,text=True).stdout.strip()
    print(t)
    kv=dict(x.split('=') for x in t.split()); db=kv['data_blocks']; rh=kv['root_hash']
    with open(plain,'ab') as f: f.write((out/'tree.bin').read_bytes())
    root=out/'root.ext4'; plain.rename(root)
    pay=hashlib.sha256(root.read_bytes()).hexdigest(); print('PAY',pay)
    shutil.copyfile(BASE/'v91/vmlinuz',out/'vmlinuz')
    oldinit=out/'oldinit.cpio'; run(['zstd','-d','-q','-f',str(BASE/'v91/initrd.img'),'-o',str(oldinit)])
    env=dict(os.environ,ANOS_PAYLOAD_SHA256=pay,ANOS_DATA_BLOCKS=str(db),ANOS_ROOT_HASH=rh,ANOS_VERITY_SALT=SALT)
    run([sys.executable,str(REPO/'lab/fix-initrd-descriptor.py'),str(oldinit),str(out/'initrd2.cpio')],env=env)
    run(['zstd','-19','-q','-f',str(out/'initrd2.cpio'),'-o',str(out/'initrd.img')])
    for f in ('oldinit.cpio','initrd2.cpio','tree.bin'): (out/f).unlink()
    manifest=run([sys.executable,str(REPO/'image/firmware-package.py'),'manifest',str(out),str(version)],capture_output=True,text=True).stdout
    (out/'manifest.json').write_text(manifest)
    run(['openssl','pkeyutl','-sign','-rawin','-inkey',str(PRIV),'-in',str(out/'manifest.json'),'-out',str(out/'manifest.sig')])
    run([sys.executable,str(REPO/'image/firmware-package.py'),'verify',str(out),str(PUB)])
    print('REBLESS_OK',version,hashlib.sha256(manifest.encode()).hexdigest(),pay,rh)
for v in (91,92): rebless(v)
# delta for arm-delta must be rebuilt for the new test v92 root (root is non-deterministic)
run([sys.executable, str(REPO/'lab/make-root-delta.py'),
     str(WORK/'pkg-test-v91/root.ext4'), str(WORK/'pkg-test-v92/root.ext4'),
     str(WORK/'pkg-test-v92/root.delta.gz')])
