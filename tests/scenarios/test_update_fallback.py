#!/usr/bin/python3
"""anos-update install: if the block delta does not match active root,
it must download root.ext4.zst, unpack it and call arm (full signed image)."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(tempfile.mkdtemp())
carrier = root / 'carrier'
slots = carrier / 'ANOS/slots'
active = 'a' * 64
(slots / active).mkdir(parents=True)
(slots / active / 'manifest.json').write_text(json.dumps({'version': 9}))
(slots / 'boot.cfg').write_text('# active=%s\n' % active)
log = root / 'calls.log'
firmware = root / 'firmware'
firmware.write_text('#!/bin/sh\necho "$1" >> %s\n[ "$1" = arm ]\n' % log)
firmware.chmod(0o755)

spec = importlib.util.spec_from_file_location('anos_update_test', Path(__file__).parents[2] / 'image/anos-update.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
mod.CARRIER = carrier
mod.SLOTS = slots
mod.FIRMWARE = str(firmware)
mod.PUBLIC_KEY = root / 'public.pem'
mod.STATUS = root / 'status.json'
mod._remote_manifest = lambda source: (b'{}', b'x', {'version': 10})
mod._state_snapshot = lambda version: str(root / 'snapshot.tar.gz')
root_data = b'new root bytes'
zst_src = root / 'root.ext4'
zst_src.write_bytes(root_data)
zst = root / 'root.ext4.zst'
subprocess.run(['zstd', '-q', '-f', '-o', str(zst), str(zst_src)], check=True)
blob = zst.read_bytes()

def fake_download(source, name, destination):
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    if name == 'root.ext4.zst':
        Path(destination).write_bytes(blob)
    elif name == 'root.delta.gz':
        Path(destination).write_bytes(b'bad-delta')
    else:
        Path(destination).write_bytes(b'x')
mod._download = fake_download
mod.cmd_install('http://example.invalid')
calls = log.read_text().splitlines()
assert calls[:2] == ['arm-delta', 'arm'], calls
print('update fallback test: OK, calls =', calls)

# A failed state snapshot must abort before any download/arm.
mod._state_snapshot = lambda version: (_ for _ in ()).throw(RuntimeError('no space'))
try:
    mod.cmd_install('http://example.invalid')
except SystemExit as error:
    assert 'снимок state' in str(error), error
else:
    raise AssertionError('update continued without a state snapshot')
print('update snapshot-required test: OK')
