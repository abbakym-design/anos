#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
if [[ $# -gt 1 ]]; then
    printf '%s\n' 'Использование: lab/Check-Acer.command [IP Acer]' >&2
    exit 2
fi
if [[ $# -eq 1 ]]; then
    export ANOS_ACER_IP="$1"
fi
identity=$(image/out/Connect-to-Acer.command 'hostname; id -u')
if [[ "$identity" != $'anos-acer\n0' ]]; then
    printf '%s\n' 'Остановлено: SSH не подтвердил anos-acer и UID 0.' >&2
    exit 1
fi
mkdir -p reports/stage-0
stamp=$(date -u +%Y%m%dT%H%M%SZ)
report="reports/stage-0/${stamp}-acer-hardware.json"
pending=$(mktemp "${TMPDIR:-/tmp}/anos-acer-hardware.XXXXXX")
trap 'rm -f -- "$pending"' EXIT
image/out/Connect-to-Acer.command 'python3 -' < lab/collect-stage0-hardware.py > "$pending"
python3 - "$pending" "$report" <<'PY'
import json, pathlib, sys
source, target = map(pathlib.Path, sys.argv[1:])
data = json.loads(source.read_text())
assert data['machine'] == 'x86_64', 'Unexpected machine architecture'
target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
print('Сохранено:', target)
print('CPU:', data['cpuModel'])
print('Прошивка:', data['firmware'])
memory = data['memory']
if 'usedExcludingAvailableKiB' in memory:
    print('Занято памяти без доступного кеша: %.3f ГиБ' % (memory['usedExcludingAvailableKiB'] / 1024**2))
print('Загрузка:', data['bootTime'].get('output', 'нет замера').strip())
print('Это инвентаризация; готовность интерфейса и декодирование видео проверяются отдельно.')
PY
