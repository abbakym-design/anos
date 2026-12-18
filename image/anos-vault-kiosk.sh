#!/bin/sh
set -eu
/opt/anos/electron/electron --ozone-platform=wayland /opt/anos/apps/ai-shell/vault-gate.cjs
export ANOS_VAULT_DATA=/run/anos-vault/session/data
exec "$@"
