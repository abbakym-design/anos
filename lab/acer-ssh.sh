#!/bin/sh
exec ssh -F /dev/null -i "$HOME/.ssh/id_ed25519" \
  -o IdentitiesOnly=yes -o ConnectTimeout=8 \
  -o HostKeyAlias=anos-acer-ab-lab -o StrictHostKeyChecking=yes \
  -o GlobalKnownHostsFile=/dev/null \
  -o UserKnownHostsFile=/Users/Pavel/KIMI/newmain/ANOS-final/lab/vm/installer/acer-ab-lab/known_hosts \
  "root@${ANOS_ACER_IP:-192.168.50.55}" "$@"
