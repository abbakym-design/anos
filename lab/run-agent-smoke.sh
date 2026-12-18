#!/usr/bin/env bash
set -euo pipefail
set +x
unset OPENCODE_API_KEY opencode_key

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
shell_app="$root/apps/ai-shell"
electron="$shell_app/node_modules/.bin/electron"
if [[ ! -x "$electron" ]]; then
    printf '%s\n' 'Установите зависимости AI Shell в сборочной VM.' >&2
    exit 1
fi

printf '%s\n' 'Тест использует платную модель OpenCode Console DeepSeek V4.1 Flash.' >/dev/tty
if ! IFS= read -rs -p 'Ключ OpenCode (ввод скрыт). Enter запускает тест: ' opencode_key </dev/tty; then
    exit 1
fi
printf '\n' >/dev/tty
if [[ -z "$opencode_key" ]]; then
    printf '%s\n' 'Ключ OpenCode не введён.' >&2
    exit 1
fi

printf '%s\n' "$opencode_key" | "$electron" "$shell_app" --agent-smoke --opencode-key-stdin
