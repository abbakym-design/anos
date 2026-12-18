#!/usr/bin/env python3
"""Read-only hardware inventory; emits no credentials, network profiles or process arguments."""
import datetime
import json
import pathlib
import platform
import re
import shutil
import subprocess


def command(args, timeout=15):
    if not shutil.which(args[0]):
        return {"available": False}
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return {"available": True, "exit": result.returncode, "output": (result.stdout + result.stderr)[-24000:]}
    except subprocess.TimeoutExpired:
        return {"available": True, "timeout": True}


def read(path):
    try:
        return pathlib.Path(path).read_text().strip()
    except OSError:
        return None


def diagnostic(name):
    # Only these fixed, credential-free reports are read from the kiosk runtime.
    text = read('/run/anos-kiosk/' + name)
    try:
        return json.loads(text) if text else None
    except ValueError:
        return {'error': 'invalid diagnostic JSON'}


memory = {}
for line in (read('/proc/meminfo') or '').splitlines():
    name, value = line.split(':', 1)
    if name in ['MemTotal', 'MemAvailable', 'MemFree', 'SwapTotal', 'SwapFree', 'Cached', 'SReclaimable']:
        memory[name + 'KiB'] = int(value.strip().split()[0])
if 'MemTotalKiB' in memory and 'MemAvailableKiB' in memory:
    memory['usedExcludingAvailableKiB'] = memory['MemTotalKiB'] - memory['MemAvailableKiB']

cpu = read('/proc/cpuinfo') or ''
gpu = []
for card in sorted(pathlib.Path('/sys/class/drm').glob('card[0-9]*')):
    if not re.fullmatch(r'card\d+', card.name):
        continue
    device = card / 'device'
    driver = device / 'driver'
    gpu.append({'card': card.name, 'vendor': read(device/'vendor'), 'device': read(device/'device'), 'driver': driver.resolve().name if driver.exists() else None})

outputs = []
for connector in sorted(pathlib.Path('/sys/class/drm').iterdir()):
    if (connector/'status').exists():
        outputs.append({'name': connector.name, **{name: read(connector/name) for name in ['status', 'enabled', 'dpms', 'modes']}})
backlight = [{'name': p.name, **{name: read(p/name) for name in ['brightness', 'actual_brightness', 'max_brightness', 'bl_power']}} for p in pathlib.Path('/sys/class/backlight').iterdir()]

report = {
    'timeUTC': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'kernel': platform.release(), 'machine': platform.machine(),
    'virtualization': command(['systemd-detect-virt']),
    'firmware': 'UEFI' if pathlib.Path('/sys/firmware/efi').exists() else 'BIOS',
    'cpuModel': next((x.split(':', 1)[1].strip() for x in cpu.splitlines() if x.startswith('model name')), None),
    'logicalCPUs': sum(x.startswith('processor') for x in cpu.splitlines()),
    'sse42': bool(re.search(r'\bsse4_2\b', cpu)),
    'memory': memory,
    'acceptanceMemoryLimit': next((x for x in (read('/proc/cmdline') or '').split() if re.fullmatch(r'mem=\d+[KGM]', x)), None),
    'shellStartup': diagnostic('startup-metrics.json'),
    'chatReady': diagnostic('chat-ready.json'),
    'shellVideoCheck': diagnostic('video-check.json'),
    'i965PackageSHA256': read('/opt/anos/share/build/i965-package.sha256'),
    'bootTime': command(['systemd-analyze', 'time']),
    'kioskUnit': command(['systemctl', 'show', 'anos-kiosk.service', '--property=ActiveState,SubState,ActiveEnterTimestampMonotonic,ExecMainStartTimestampMonotonic']),
    'gpu': gpu,
    'displayOutputs': outputs,
    'backlight': backlight,
    'vaapi': command(['vainfo', '--display', 'drm']),
    'zram': command(['zramctl', '--output', 'NAME,ALGORITHM,DISKSIZE,DATA,COMPR,TOTAL']),
    'processMemory': command(['ps', '-eo', 'comm,rss', '--sort=-rss']),
    'notes': [
        'Service activation is not a measurement of the first visible frame or input readiness.',
        'vainfo capability support is not proof of hardware decoding by Chromium.',
        'An idle memory sample must be taken on the target ANOS kiosk with the required modules running.',
    ],
}
print(json.dumps(report, ensure_ascii=False, indent=2))
