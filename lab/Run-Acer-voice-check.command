#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
case "${1:-}" in
  '') mode='' ;;
  --manual-only) mode=' --manual-only' ;;
  --ui-smoke) mode=' --ui-smoke' ;;
  --automated-only) mode=' --automated-only' ;;
  *) echo 'Usage: Run-Acer-voice-check.command [--manual-only|--ui-smoke|--automated-only]' >&2; exit 2 ;;
esac
identity=$(image/out/Connect-to-Acer.command 'hostname; id -u' < /dev/null)
[[ "$identity" == $'anos-acer\n0' ]] || exit 1
image/out/Connect-to-Acer.command 'test -x /opt/anos/voice/bin/whisper-server; test -x /opt/anos/voice/bin/arecord; test -f /opt/anos/voice/share/ggml-base.bin; test ! -f /run/systemd/system/anos-kiosk.service.d/90-voice-lab.conf' < /dev/null
scratch=$(mktemp -d "${TMPDIR:-/tmp}/anos-voice-tools.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
python3 - "$scratch/tools.tar" <<'PY'
import pathlib, sys, tarfile
with tarfile.open(sys.argv[1], 'w') as archive:
    for source in pathlib.Path('lab').glob('voice-check*'):
        archive.add(source, arcname=source.name)
    archive.add('lab/acer-voice-runner.py', arcname='acer-voice-runner.py')
    for source in pathlib.Path('lab/fixtures/voice/wav').glob('*.wav'):
        archive.add(source, arcname='fixtures/' + source.name)
PY
image/out/Connect-to-Acer.command 'install -d -o anos-kiosk -g anos-kiosk -m 700 /run/anos-stage0-voice; tar -xf - -C /run/anos-stage0-voice; chown -R anos-kiosk:anos-kiosk /run/anos-stage0-voice; ln -sfn /opt/anos/apps/ai-shell/h264-smoke.mp4 /run/anos-stage0-voice/h264-smoke.mp4' < "$scratch/tools.tar"
rm -rf -- "$scratch"
trap - EXIT
exec image/out/Connect-to-Acer.command "python3 /run/anos-stage0-voice/acer-voice-runner.py$mode"
