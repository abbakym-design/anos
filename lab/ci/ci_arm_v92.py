#!/usr/bin/env python3
import argparse, runpy, subprocess, sys, tempfile, time, re
from pathlib import Path
RH=Path('/home/pavel/anos-ci'); REPO=RH/'repo'; WORK=RH/'work'; PUB=RH/'keys/test-public.pem'
TARGET=Path(sys.argv[1]); PKG=WORK/'pkg-test-v92'
def run(c,**kw): print('+',' '.join(map(str,c)),flush=True); return subprocess.run(c,check=True,**kw)
dev=run(['losetup','--find','--show','--partscan',str(TARGET)],capture_output=True,text=True).stdout.strip(); time.sleep(1)
try:
    with tempfile.TemporaryDirectory(dir=str(WORK)) as td:
        ep, cp=Path(td)/'esp', Path(td)/'carrier'; ep.mkdir(); cp.mkdir()
        run(['mount',dev+'p1',str(ep)]); run(['mount',dev+'p2',str(cp)])
        try:
            uuid=run(['blkid','-o','value','-s','UUID',dev+'p2'],capture_output=True,text=True).stdout.strip()
            m=runpy.run_path(str(REPO/'image/firmware-package.py'))
            g=m['systemd_boot_sync'].__globals__
            g['SYSTEMD_BOOT_ESP']=ep
            g['_cmdline_value']=lambda name: uuid if name=='anos.carrier' else None
            g['_bootctl']=lambda *a,**k: 0
            g=m['update_slots'](argparse.Namespace(command='arm-delta',carrier=cp,package=PKG,public_key=PUB))
            print('ARMED',g)
            print((cp/'ANOS/slots/boot.cfg').read_text().splitlines()[:6])
        finally:
            run(['umount',str(ep)]); run(['umount',str(cp)])
finally:
    run(['losetup','-d',dev])
