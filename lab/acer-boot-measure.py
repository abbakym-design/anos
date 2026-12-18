#!/usr/bin/env python3
"""Холодный замер NF-1/NF-2 на Acer: перезагрузка, SSH-разблокировка, готовность чата.

PIN передаётся переменной окружения ANOS_TEST_PIN (не пишется в файлы).
Синопсис: python3 acer-boot-measure.py <ip>
"""
import json
import os
import socket
import subprocess
import sys
import time

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.50.55"
PIN = os.environ.get("ANOS_TEST_PIN")
SSH = ["ssh", "-F", "/dev/null", "-i", os.path.expanduser("~/.ssh/id_ed25519"),
       "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=3",
       "-o", "HostKeyAlias=anos-acer-ab-lab", "-o", "StrictHostKeyChecking=yes",
       "-o", "GlobalKnownHostsFile=/dev/null",
       "-o", "UserKnownHostsFile=%s" % os.path.expanduser(
           "~/KIMI/newmain/ANOS/lab/vm/installer/acer-ab-lab/known_hosts"),
       "root@" + IP]

UNLOCK = """
import socket, sys, json
line = json.dumps({"action": "unlock", "pin": sys.argv[1]}) + chr(10)
with socket.socket(socket.AF_UNIX) as c:
    c.connect("/run/anos-vault-control.sock")
    c.sendall(line.encode())
    with c.makefile("rb") as f:
        sys.stdout.write(f.readline(8192).decode())
"""

def ssh_run(cmd, timeout=20):
    return subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=timeout)

def wait_ssh(deadline=180):
    start = time.time()
    while time.time() - start < deadline:
        try:
            r = ssh_run("true", timeout=6)
            if r.returncode == 0:
                return time.time() - start
        except subprocess.TimeoutExpired:
            pass
        time.sleep(2)
    raise SystemExit("SSH did not come up")

def main():
    if not PIN:
        raise SystemExit("ANOS_TEST_PIN is required")
    print("[cold] waiting for SSH after reboot...")
    ssh_at = wait_ssh()
    print(f"SSH available after {ssh_at:.1f}s of polling")
    boot = time.time()
    # uptime гостя на момент доступности SSH
    r = ssh_run("cat /proc/uptime | cut -d' ' -f1")
    print(f"guest uptime at SSH: {r.stdout.strip()}s")
    # разблокировка Сейфа по SSH
    r = ssh_run("runuser -u anos-kiosk -- python3 - %s <<'PYEOF'\n%sPYEOF" % (PIN, UNLOCK), timeout=60)
    print("unlock result:", r.stdout.strip() or r.stderr.strip()[-200:])
    # ждём готовности чата
    start = time.time()
    while time.time() - start < 420:
        r = ssh_run("cat /run/anos-kiosk/chat-ready.json 2>/dev/null", timeout=8)
        if r.stdout.strip().startswith("{"):
            print("chat-ready:", r.stdout.strip())
            break
        time.sleep(3)
    else:
        print("chat-ready timeout")
    r = ssh_run("cat /run/anos-kiosk/chat-ready.json 2>/dev/null; grep -o 'anos.generation=[a-f0-9]*' /proc/cmdline; cat /proc/uptime | cut -d' ' -f1")
    print("final:", r.stdout.strip())

if __name__ == "__main__":
    main()
