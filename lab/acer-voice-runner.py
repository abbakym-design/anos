"""Run the temporary voice laboratory as the kiosk user, never as root."""
import json, os, pathlib, pwd, re, signal, subprocess, sys, time

work = pathlib.Path('/run/anos-stage0-voice')
account = pwd.getpwnam('anos-kiosk')
env = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'HOME': str(work),
       'XDG_RUNTIME_DIR': f'/run/user/{account.pw_uid}', 'WAYLAND_DISPLAY': 'wayland-0',
       'ANOS_VOICE_WORK': str(work), 'TMPDIR': str(work)}


def interrupted(_signum, _frame):
    raise KeyboardInterrupt


signal.signal(signal.SIGHUP, interrupted)
signal.signal(signal.SIGTERM, interrupted)
override = pathlib.Path('/run/systemd/system/anos-kiosk.service.d/90-voice-lab.conf')
manual_only = sys.argv[1:] == ['--manual-only']
ui_smoke = sys.argv[1:] == ['--ui-smoke']
automated = sys.argv[1:] == ['--automated-only']
if sys.argv[1:] and not (manual_only or ui_smoke or automated):
    raise SystemExit('Usage: acer-voice-runner.py [--manual-only|--ui-smoke|--automated-only]')
if override.exists():
    raise SystemExit('A voice test is already configured')
try:
    for name in ['ready', 'result.json', 'preview.png', 'whisper.sock']:
        (work / name).unlink(missing_ok=True)
    subprocess.run(['systemd-run', '--quiet', '--collect', '--unit=anos-stage0-stt',
                    '--uid=anos-kiosk', '--property=NoNewPrivileges=yes',
                    '--property=PrivateNetwork=yes', '--property=ProtectSystem=strict',
                    '--property=ProtectHome=yes', '--property=RestrictAddressFamilies=AF_UNIX',
                    '--property=UMask=0077', '--property=RuntimeMaxSec=45min',
                    '--property=StandardOutput=null', '--property=StandardError=null',
                    '--property=ReadWritePaths=' + str(work), '--working-directory=' + str(work),
                    '/opt/anos/voice/bin/whisper-server', '--host', str(work / 'whisper.sock'),
                    '--model', '/opt/anos/voice/share/ggml-base.bin', '--threads', '4',
                    '--language', 'auto', '--no-gpu', '--max-context', '0', '--no-fallback',
                    '--best-of', '1', '--beam-size', '1'], check=True)
    start = time.monotonic()
    while not (work / 'whisper.sock').exists():
        state = subprocess.run(['systemctl', 'is-active', 'anos-stage0-stt.service'], capture_output=True, text=True).stdout.strip()
        if state not in ['active', 'activating']:
            raise RuntimeError('STT exited before creating its private socket')
        if time.monotonic() - start > 35:
            raise RuntimeError('STT did not create its private socket')
        time.sleep(.2)
    # One shell at a time: an extra Electron shell would distort NF-5 memory.
    # The override lives in RAM and is removed on exit; the USB unit is untouched.
    override.parent.mkdir(parents=True, exist_ok=True)
    override.write_text('[Service]\nExecStart=\n'
                        'ExecStart=/usr/bin/dbus-run-session -- /usr/bin/cage -m last -- '
                        '/opt/anos/electron/electron --ozone-platform=wayland '
                        '--enable-features=AcceleratedVideoDecodeLinuxGL '
                        '/run/anos-stage0-voice/voice-check.cjs' + (' ' + sys.argv[1] if sys.argv[1:] else '') + '\n'
                        'Environment=ANOS_VOICE_WORK=/run/anos-stage0-voice\n'
                        'StandardOutput=null\nStandardError=null\nRestart=no\n')
    subprocess.run(['systemctl', 'daemon-reload'], check=True)
    subprocess.run(['systemctl', 'restart', 'anos-kiosk.service'], check=True)
    ready = False
    while True:
        state = subprocess.run(['systemctl', 'is-active', 'anos-kiosk.service'], capture_output=True, text=True).stdout.strip()
        if state not in ['active', 'activating']:
            break
        if not ready and (work / 'ready').exists():
            ready = True
            print('ANOS_VOICE_MANUAL_READY', flush=True)
        if time.monotonic() - start > (360 if automated else 40 * 60):
            raise TimeoutError('Voice laboratory time limit reached')
        time.sleep(.5)
    print('ANOS_VOICE_WINDOW_CLOSED', flush=True)
    if automated:
        result = json.loads((work / 'result.json').read_text())
        if not result.get('automatedPassed') or result.get('error'):
            raise SystemExit('Automated local workload did not pass')
finally:
    if override.exists():
        subprocess.run(['systemctl', 'stop', 'anos-kiosk.service'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        override.unlink()
        subprocess.run(['systemctl', 'daemon-reload'], check=True)
        subprocess.run(['systemctl', 'start', 'anos-kiosk.service'], check=True)
    # Detached private OpenCode processes may outlive Electron on a signal.
    for entry in pathlib.Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cwd = str((entry / 'cwd').resolve())
            if entry.stat().st_uid == account.pw_uid and (cwd == str(work) or cwd.startswith(str(work) + '/')):
                os.kill(int(entry.name), signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
    subprocess.run(['systemctl', 'stop', 'anos-stage0-stt.service'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    snapshot = work / 'mixer-before.json'
    if snapshot.is_file():
        for item in json.loads(snapshot.read_text()):
            if item.get('name') in ['Capture Source', 'Capture Volume', 'Capture Switch'] and re.fullmatch(r'(?:on|off|\d+)(?:,(?:on|off|\d+))*', item.get('values', '')):
                subprocess.run(['/opt/anos/voice/bin/amixer', '-q', '-c', 'PCH', 'cset', 'name=' + item['name'], item['values']], check=True)
        snapshot.unlink()
