#!/usr/bin/env python3
"""Ожидание загрузки v10 на Acer: SSH, unlock, контроль chat-ready и confirm.

PIN передаётся через переменную окружения ANOS_TEST_PIN, не пишется в файлы.
Синопсис: python3 lab/v10-boot-watch.py
"""
import json
import os
import socket
import subprocess
import sys
import time

SSH = ["ssh", "-F", "/dev/null", "-i", os.path.expanduser("~/.ssh/id_ed25519"),
       "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=3",
       "-o", "HostKeyAlias=anos-acer-ab-lab", "-o", "StrictHostKeyChecking=yes",
       "-o", "GlobalKnownHostsFile=/dev/null",
       "-o", "UserKnownHostsFile=" + os.path.expanduser(
           "~/KIMI/newmain/ANOS-final/lab/vm/installer/acer-ab-lab/known_hosts"),
       "root@192.168.50.55"]

UNLOCK = """
import socket, sys, json
line = json.dumps({"action": "unlock", "pin": sys.argv[1]}) + chr(10)
with socket.socket(socket.AF_UNIX) as c:
    c.connect("/run/anos-vault-control.sock")
    c.sendall(line.encode())
    with c.makefile("rb") as f:
        sys.stdout.write(f.readline(8192).decode())
"""


def run(cmd, timeout=30, inp=None):
    return subprocess.run(SSH + [cmd], capture_output=True, text=True,
                          timeout=timeout, input=inp)


def main():
    pin = os.environ.get("ANOS_TEST_PIN")
    if not pin:
        raise SystemExit("ANOS_TEST_PIN is required")
    boot_wall = time.time()
    print("[watch] жду SSH после перезагрузки...")
    while time.time() - boot_wall < 300:
        try:
            if run("true", timeout=6).returncode == 0:
                break
        except subprocess.TimeoutExpired:
            pass
        time.sleep(2)
    else:
        raise SystemExit("SSH не поднялся за 300 с")
    print(f"[watch] SSH поднялся через {time.time() - boot_wall:.0f} с")
    r = run("cat /proc/uptime | cut -d' ' -f1; grep -o 'anos.generation=[a-f0-9]*' /proc/cmdline")
    print("[watch] uptime/gen:", r.stdout.strip().replace("\n", " "))
    # Разблокировка Сейфа
    unlock_cmd = ("runuser -u anos-kiosk -- python3 - %s <<'PYEOF'\n%sPYEOF"
                  % (pin, UNLOCK))
    t0 = time.time()
    r = run(unlock_cmd, timeout=90)
    print(f"[watch] unlock за {time.time() - t0:.1f} c:", r.stdout.strip()[:120])
    # Ждём chat-ready (v10: экран PIN должен сам уйти в чат за ~1,5-3 с)
    t0 = time.time()
    while time.time() - t0 < 420:
        r = run("cat /run/anos-kiosk/chat-ready.json 2>/dev/null", timeout=8)
        if r.stdout.strip().startswith("{"):
            print(f"[watch] chat-ready через {time.time() - t0:.0f} c после unlock")
            print("[watch]", r.stdout.strip())
            break
        time.sleep(3)
    else:
        print("[watch] chat-ready НЕ наступил за 420 с — проверяю состояние")
        r = run("systemctl is-active anos-kiosk; cat /run/anos-kiosk/chat-ready.json 2>/dev/null; "
                "journalctl -b --no-pager | grep -iE 'vault|confirm' | tail -5")
        print(r.stdout)
        sys.exit(1)
    # Подтверждение слота
    time.sleep(10)
    r = run("head -3 /run/anos-firmware/ANOS/slots/boot.cfg; "
            "journalctl -b --no-pager | grep -i confirmed | tail -2")
    print("[watch] boot.cfg/confirm:", r.stdout.strip()[:400])


if __name__ == "__main__":
    main()
