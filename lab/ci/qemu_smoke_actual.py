#!/usr/bin/env python3
"""QEMU smoke of the ACTUAL production-signed candidate package.

Run as root on the VDS runner:
  qemu_smoke_actual.py PACKAGE_DIR EXPECTED_MANIFEST_SHA VERSION

It creates a target from the production-signed v91 base, arms PACKAGE_DIR
with full `firmware-package arm` (production public key), boots the candidate
through one-shot QEMU, sends the known PIN, and requires slot confirmation.
"""
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('/home/pavel/anos-ci')
REPO = ROOT / 'repo'
WORK = ROOT / 'work'
LOGS = WORK / 'smoke-logs'
PUB = ROOT / 'keys/prod-public.pem'
TARGET = WORK / 'target-v91-actual.img'


def run(cmd, **kw):
    print('+', ' '.join(map(str, cmd)), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def load_smoke():
    spec = importlib.util.spec_from_file_location('qemu_smoke_v92', REPO / 'lab/ci/qemu_smoke_v92.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(package_arg, expected_sha, version_arg):
    package = Path(package_arg).resolve()
    manifest_bytes = (package / 'manifest.json').read_bytes()
    actual_sha = hashlib.sha256(manifest_bytes).hexdigest()
    if actual_sha != expected_sha:
        raise SystemExit('actual smoke: manifest SHA mismatch %s != %s' % (actual_sha, expected_sha))
    manifest = json.loads(manifest_bytes)
    if manifest.get('version') != int(version_arg):
        raise SystemExit('actual smoke: manifest version mismatch')
    run([sys.executable, str(REPO / 'image/firmware-package.py'), 'verify', str(package), str(PUB)])
    LOGS.mkdir(parents=True, exist_ok=True)
    run([sys.executable, str(REPO / 'lab/ci/ci_make_v91_target_actual.py')])
    run([sys.executable, str(REPO / 'lab/ci/ci_arm_actual.py'), str(TARGET), str(package)])
    smoke = load_smoke()
    smoke.TARGET = TARGET
    smoke.CAND = actual_sha
    smoke.LOGS = LOGS
    vars_path = LOGS / ('vars-actual-v%s.fd' % version_arg)
    smoke.make_vars_one_shot(vars_path)
    proc, serial, mon = smoke.start_qemu(vars_path, 'actual-v%s' % version_arg)
    print('actual smoke: boot started', proc.pid, flush=True)
    time.sleep(120)
    smoke.screendump(mon, 'actual-v%s-before-pin.ppm' % version_arg)
    smoke.send_pin(mon)
    time.sleep(20)
    smoke.screendump(mon, 'actual-v%s-after-pin.ppm' % version_arg)
    time.sleep(90)
    smoke.stop(proc)
    bc = smoke.boot_cfg()
    active, candidate = smoke.parse_state(bc)
    print('actual smoke state', active, candidate, flush=True)
    if active != actual_sha or candidate is not None:
        raise SystemExit('actual smoke: confirmation FAILED')
    print('ACTUAL_SMOKE_OK', actual_sha, flush=True)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit('usage: qemu_smoke_actual.py PACKAGE_DIR EXPECTED_MANIFEST_SHA VERSION')
    main(*sys.argv[1:])
