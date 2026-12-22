#!/usr/bin/env python3
"""Exercise PIN, lockout and reset on an empty, disposable QEMU carrier."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time


SESSION = Path("/run/anos-vault/session")
STORE = Path("/run/anos-firmware/ANOS/session-vault")
CONNECT = """
import socket
import sys
with socket.socket(socket.AF_UNIX) as client:
    client.connect('/run/anos-vault-control.sock')
    client.sendall(sys.stdin.buffer.readline())
    with client.makefile('rb') as stream:
        sys.stdout.buffer.write(stream.readline(8192))
"""


def request(action, **parameters):
    line = json.dumps(dict(action=action, **parameters)) + "\n"
    response = subprocess.run(
        ["runuser", "-u", "anos-kiosk", "--", "python3", "-c", CONNECT],
        input=line, text=True, capture_output=True, check=True, timeout=100,
    )
    return json.loads(response.stdout)


def lock():
    subprocess.run(["/opt/anos/bin/anos-vault", "lock"], check=True, timeout=30)
    if SESSION.is_mount():
        raise RuntimeError("session is still mounted")


def expect_state(result, value):
    if result.get("state") != value:
        raise RuntimeError(f"expected state {value}, got {result}")


def main():
    if os.getuid() != 0 or sys.argv[1:] != ["--disposable-carrier"]:
        raise SystemExit("Run as root on a disposable QEMU carrier")
    vendor = Path("/sys/class/dmi/id/sys_vendor").read_text().strip()
    product = Path("/sys/class/dmi/id/product_name").read_text().strip()
    if "QEMU" not in vendor + product:
        raise SystemExit("QEMU required")
    if STORE.exists() or SESSION.is_mount():
        raise SystemExit("Carrier must start with an empty vault")

    expect_state(request("status"), "new")
    pin = "1372950846"
    expect_state(request("enroll", pin=pin), "open")
    private = SESSION / "data" / "qemu-session-canary"
    private.write_bytes(b"synthetic session")
    outside = Path("/run/anos-firmware/ANOS/slots/boot.cfg")
    original_config = outside.read_bytes()
    lock()
    expect_state(request("status"), "locked")
    if private.exists():
        raise RuntimeError("private data is accessible while locked")
    rejected = request("unlock", pin="9000000000")
    if rejected.get("error") != "Incorrect PIN.":
        raise RuntimeError(f"incorrect PIN not rejected: {rejected}")
    retry = request("unlock", pin=pin).get("retry")
    if not isinstance(retry, int) or retry < 1:
        raise RuntimeError("retry delay is missing")
    time.sleep(retry)
    expect_state(request("unlock", pin=pin), "open")
    if private.read_bytes() != b"synthetic session":
        raise RuntimeError("session state did not survive the lock")
    lock()
    expect_state(request("reset", confirmation="DELETE VAULT"), "new")
    if SESSION.is_mount() or private.exists() or (STORE / "vault.luks").exists():
        raise RuntimeError("reset left session data available")
    if outside.read_bytes() != original_config:
        raise RuntimeError("reset changed the firmware slot configuration")

    print(json.dumps({
        "locked_session_unmounted": True,
        "wrong_pin_rejected": True,
        "retry_seconds": retry,
        "correct_pin_restores_session": True,
        "reset_removes_local_vault": True,
        "boot_configuration_unchanged": True,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
