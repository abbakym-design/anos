#!/usr/bin/env python3
"""NF-1 boot watch: после перезагрузки Acer снимает ядерную временную шкалу
до экрана Wi-Fi (маркер vault-network-paint) БЕЗ разблокировки Сейфа и без PIN.

Запуск на Mac сразу перед/после нажатия кнопки питания:
    python3 lab/nf1-boot-watch.py [порог_сек]
Секундомер владельца даёт стену «кнопка питания -> экран Wi-Fi»;
этот скрипт даёт слагаемое «старт ядра -> экран Wi-Fi».
BIOS+GRUB = стена - ядерное время.
"""
import json
import os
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


def run(cmd, timeout=30):
    return subprocess.run(SSH + [cmd], capture_output=True, text=True,
                          timeout=timeout)


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 240
    start = time.time()
    print("[nf1] жду SSH после перезагрузки...")
    while time.time() - start < limit:
        try:
            if run("true", timeout=6).returncode == 0:
                break
        except subprocess.TimeoutExpired:
            pass
        time.sleep(1)
    else:
        raise SystemExit("SSH не поднялся за %d с" % limit)
    print("[nf1] SSH поднялся через %.0f с после начала наблюдения"
          % (time.time() - start))

    # Маркер перезаписывается при каждой отрисовке сетевого раздела экрана
    # Сейфа (в т.ч. после автоблокировки на 300 с), поэтому первое прочитанное
    # значение и есть первая отрисовка после загрузки.
    first_paint = None
    t0 = time.time()
    while time.time() - t0 < 120:
        r = run("cat /run/anos-kiosk/vault-network-paint.json 2>/dev/null",
                timeout=8)
        if r.stdout.strip().startswith("{"):
            first_paint = json.loads(r.stdout.strip())
            print("[nf1] первая отрисовка экрана сети:", first_paint)
            break
        time.sleep(1)
    if first_paint is None:
        print("[nf1] маркер отрисовки не появился за 120 с")

    r = run("cat /proc/uptime | cut -d' ' -f1; "
            "grep -o 'anos.generation=[a-f0-9]*' /proc/cmdline")
    print("[nf1] uptime/generation:", r.stdout.strip().replace("\n", " "))

    r = run("systemd-analyze 2>/dev/null | head -2; "
            "cat /run/anos-kiosk/startup-metrics.json 2>/dev/null")
    print("[nf1] systemd-analyze/metrics:")
    print(r.stdout.strip() or "  (нет данных)")

    r = run("journalctl -b -o short-monotonic --no-pager | "
            "grep -E 'graphical.target reached|Started anos-kiosk|"
            "Reached target Graphical' | head -4")
    print("[nf1] журнал:")
    print(r.stdout.strip() or "  (нет данных)")

    if first_paint:
        net = first_paint.get("networkScreenBootSeconds")
        print("[nf1] ИТОГ (ядерное время): экран сети - %s с от старта ядра; "
              "стена = BIOS+GRUB + это значение (владелец фиксирует "
              "секундомером)" % net)


if __name__ == "__main__":
    main()
