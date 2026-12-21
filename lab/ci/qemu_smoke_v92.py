#!/usr/bin/env python3
"""Automated v91 -> v92 QEMU/KVM OTA smoke (test key only) on the VDS runner.

Steps: build v92, rebless test base v91 + v92 with test public key, create v91
target (known PIN vault), arm candidate, boot via OVMF with LoaderEntryOneShot,
send PIN, assert confirm; rebuild target, arm, boot without PIN, reboot and
assert rollback to v91.  Uses persistent VDS fixtures in /home/pavel/anos-ci.
"""
import hashlib, json, os, re, shutil, socket, subprocess, sys, time
from pathlib import Path

ROOT=Path('/home/pavel/anos-ci'); REPO=ROOT/'repo'; WORK=ROOT/'work'; KEYS=ROOT/'keys'
VENV=ROOT/'venv/bin/virt-fw-vars'
OVMF_CODE='/usr/share/OVMF/OVMF_CODE_4M.fd'; OVMF_VARS='/usr/share/OVMF/OVMF_VARS_4M.fd'
TARGET=WORK/'target-v91-test.img'
CAND='619ad3298f47a18522e4cab1bdf0ee45443f4e7ef6f1895a2488048973e22323'
BASE='2b50e8b2d248c054f7e466dc8234e57827b9f4ccc3b0fa475881b19a8564cf3d'
LOGS=WORK/'smoke-logs'

def run(c, **kw):
    print('+',' '.join(map(str,c)), flush=True); return subprocess.run(c, check=True, **kw)

def boot_cfg():
    # mount carrier ro and read boot.cfg (requires root)
    dev=subprocess.check_output(['losetup','--find','--show','--partscan',str(TARGET)],text=True).strip(); time.sleep(1)
    try:
        with __import__('tempfile').TemporaryDirectory(dir=str(WORK)) as td:
            run(['mount',dev+'p2',td], stdout=subprocess.DEVNULL)
            try: return Path(td,'ANOS/slots/boot.cfg').read_text()
            finally: run(['umount',td])
    finally: run(['losetup','-d',dev])

def make_vars_one_shot(path):
    js=Path('/tmp/anos-oneshot-var.json')
    data='anos-candidate.conf'.encode('utf-16-le')+b'\0\0'
    js.write_text(json.dumps({'version':2,'variables':[{'name':'LoaderEntryOneShot','guid':'4a67b082-0a4c-41cf-b6c7-440b29bb8c4f','attr':7,'data':data.hex()}]}))
    shutil.copyfile(OVMF_VARS,path)
    run([str(VENV),'-i',str(path),'--set-json',str(js),'-o',str(path)], stdout=subprocess.DEVNULL)

def start_qemu(vars_path, tag):
    serial=LOGS/f'{tag}-serial.log'; mon=Path(f'/tmp/anos-smoke-{tag}.sock'); serial.unlink(missing_ok=True); mon.unlink(missing_ok=True)
    cmd=['qemu-system-x86_64','-enable-kvm','-machine','q35','-cpu','host','-smp','2','-m','4096',
         '-drive','if=pflash,format=raw,readonly=on,file='+OVMF_CODE,
         '-drive','if=pflash,format=raw,file='+str(vars_path),
         '-drive','file='+str(TARGET)+',format=raw,if=virtio','-display','none','-device','virtio-vga',
         '-serial','file:'+str(serial),'-monitor','unix:'+str(mon)+',server=on,wait=off',
         '-nic','user,model=virtio-net-pci','-boot','order=c']
    out=open(LOGS/f'{tag}-qemu.out','w'); proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
    for _ in range(100):
        if mon.exists(): break
        if proc.poll() is not None: raise SystemExit('qemu died, see '+str(LOGS/f'{tag}-qemu.out'))
        time.sleep(.1)
    return proc, serial, mon

def send_pin(mon):
    s=socket.socket(socket.AF_UNIX); s.settimeout(10); s.connect(str(mon))
    for c in '1234567890': s.sendall(('sendkey '+c+'\n').encode())
    s.sendall(b'sendkey ret\n'); time.sleep(1); s.recv(8192); s.close()

def screendump(mon, name):
    s=socket.socket(socket.AF_UNIX); s.settimeout(10); s.connect(str(mon))
    s.sendall(('screendump '+str(LOGS/name)+'\n').encode()); time.sleep(1); s.recv(8192); s.close()

def stop(proc):
    if proc.poll() is None: proc.terminate()
    try: proc.wait(15)
    except subprocess.TimeoutExpired: proc.kill(); proc.wait()

def parse_state(text):
    a=re.search(r'^# active=([0-9a-f]+)$',text,re.M)
    c=re.search(r'^# candidate=([0-9a-f]+)$',text,re.M)
    return (a.group(1) if a else None, c.group(1) if c else None)

def main():
    LOGS.mkdir(parents=True,exist_ok=True)
    # 1. build candidate v92; 2. rebless both to test public key
    run(['bash',str(REPO/'lab/ci/build-v92-ci.sh')])
    run([sys.executable,str(REPO/'lab/ci/ci_rebless.py')])
    global CAND, BASE
    CAND=hashlib.sha256((WORK/'pkg-test-v92/manifest.json').read_bytes()).hexdigest()
    BASE=hashlib.sha256((WORK/'pkg-test-v91/manifest.json').read_bytes()).hexdigest()
    print('EXPECT',BASE,CAND,flush=True)
    # 3. confirm path: fresh target -> arm -> one-shot -> PIN -> chat ready -> confirm
    run([sys.executable,str(REPO/'lab/ci/ci_make_v91_target_test.py')]); run([sys.executable,str(REPO/'lab/ci/ci_arm_v92.py'),str(TARGET)])
    vp=LOGS/'vars-confirm.fd'; make_vars_one_shot(vp)
    proc, serial, mon=start_qemu(vp,'confirm')
    time.sleep(120)  # let Electron/ANOS first screen reach the PIN gate
    screendump(mon,'confirm-before-pin.ppm')
    send_pin(mon)
    time.sleep(20); screendump(mon,'confirm-after-pin.ppm')
    time.sleep(90)
    stop(proc)
    bc=boot_cfg(); active,cand=parse_state(bc)
    print('CONFIRM state',active,cand,flush=True)
    if active!=CAND or cand is not None: raise SystemExit('CONFIRM FAILED')
    # 4. rollback path: fresh target -> arm -> one-shot boot candidate -> reboot w/o PIN -> v91
    run([sys.executable,str(REPO/'lab/ci/ci_make_v91_target_test.py')]); run([sys.executable,str(REPO/'lab/ci/ci_arm_v92.py'),str(TARGET)])
    vp=LOGS/'vars-rollback.fd'; make_vars_one_shot(vp)
    proc, serial, mon=start_qemu(vp,'rollback1')
    time.sleep(35)
    if ('anos.generation='+CAND) not in serial.read_text(errors='replace'): raise SystemExit('rollback: candidate did not boot')
    stop(proc)
    proc, serial, mon=start_qemu(vp,'rollback2')
    time.sleep(35)
    txt=serial.read_text(errors='replace')
    if ('anos.generation='+BASE) not in txt: raise SystemExit('ROLLBACK FAILED: no v91 generation')
    stop(proc)
    print('SMOKE_OK: confirm v92 and rollback v91',flush=True)

if __name__=='__main__': main()
