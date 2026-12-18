#!/usr/bin/env python3
"""Run abrupt QEMU resets against the disposable LUKS2 fixture."""

from __future__ import annotations

import argparse
import fcntl
import os
from pathlib import Path
import pty
import signal
import socket
import subprocess
import sys
import termios
import threading
import time


ROOT = Path(__file__).resolve().parents[1]
VM_DIR = ROOT / "lab/vm"
SSH_KEY = VM_DIR / "installer/lab-ssh-ed25519"
KNOWN_HOSTS = VM_DIR / "installer/lab-known-hosts"
GUEST_SCRIPT = "/usr/local/sbin/ac12-luks2-guest.py"
TARGET = "anos@127.0.0.1"


class QemuInstance:
    def __init__(self, process: subprocess.Popen[bytes], master_fd: int, log_path: Path):
        self.process = process
        self.master_fd = master_fd
        self.log_file = log_path.open("wb")
        self.reader = threading.Thread(target=self._read_console, daemon=True)
        self.reader.start()

    def _read_console(self) -> None:
        try:
            while True:
                try:
                    data = os.read(self.master_fd, 65536)
                except OSError:
                    return
                if not data:
                    return
                self.log_file.write(data)
                self.log_file.flush()
        finally:
            self.log_file.close()

    def close(self) -> None:
        self.reader.join(timeout=3)
        try:
            os.close(self.master_fd)
        except OSError:
            pass


def ssh_base(connect_timeout: int = 3) -> list[str]:
    return [
        "/usr/bin/ssh",
        "-F", "/dev/null",
        "-p", "2222",
        "-o", "BatchMode=yes",
        "-o", f"ConnectTimeout={connect_timeout}",
        "-o", "IdentitiesOnly=yes",
        "-o", f"UserKnownHostsFile={KNOWN_HOSTS}",
        "-o", "StrictHostKeyChecking=yes",
        "-i", str(SSH_KEY),
        TARGET,
    ]


def privileged(command: str, password: bytes, timeout: int = 120) -> str:
    result = subprocess.run(
        ssh_base() + [f"sudo -S -p '' {command}"],
        input=password,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if result.returncode:
        stderr = result.stderr.decode(errors="replace").strip()
        stdout = result.stdout.decode(errors="replace").strip()
        raise RuntimeError(f"guest command failed ({result.returncode}): {stderr or stdout}")
    return result.stdout.decode(errors="replace").strip()


def wait_for_ssh(vm: QemuInstance, timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if vm.process.poll() is not None:
            raise RuntimeError(f"QEMU exited during boot with status {vm.process.returncode}")
        try:
            result = subprocess.run(
                ssh_base(connect_timeout=2) + ["true"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=4,
            )
        except subprocess.TimeoutExpired:
            result = None
        if result is not None and result.returncode == 0:
            return
        time.sleep(1)
    raise TimeoutError("SSH did not become available within 90 seconds")


def start_vm(system_disk: Path, vault_disk: Path, log_path: Path) -> QemuInstance:
    env = os.environ.copy()
    env.update(
        {
            "ANOS_VM_DISK": str(system_disk),
            "ANOS_VM_EXTRA_DISK": str(vault_disk),
            "ANOS_VM_NIC": "user,hostfwd=tcp:127.0.0.1:2222-:22",
            "ANOS_VM_SERIAL": "stdio",
        }
    )
    master_fd, slave_fd = pty.openpty()

    def attach_controlling_terminal() -> None:
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    try:
        process = subprocess.Popen(
            [str(VM_DIR / "start.sh"), "--disk"],
            cwd=VM_DIR,
            env=env,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            preexec_fn=attach_controlling_terminal,
        )
    finally:
        os.close(slave_fd)
    return QemuInstance(process, master_fd, log_path)


def hard_power_off(vm: QemuInstance) -> None:
    process = vm.process
    if process.poll() is not None:
        raise RuntimeError(f"QEMU exited before hard power-off ({process.returncode})")
    os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=15)
    if process.returncode not in (-signal.SIGKILL, 128 + signal.SIGKILL):
        raise RuntimeError(f"unexpected QEMU exit status: {process.returncode}")
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", 2222)) != 0:
                return
        time.sleep(0.1)
    raise RuntimeError("SSH forwarding stayed open after QEMU was killed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=100)
    parser.add_argument("--first-cycle", type=int, default=1)
    parser.add_argument("--system-disk", type=Path, required=True)
    parser.add_argument("--vault-disk", type=Path, required=True)
    parser.add_argument("--password-file", type=Path, default=VM_DIR / "installer/login.txt")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.cycles < 1:
        parser.error("--cycles must be positive")
    if args.first_cycle < 1 or args.first_cycle > args.cycles:
        parser.error("--first-cycle must be between 1 and --cycles")
    system_disk = args.system_disk.resolve(strict=True)
    vault_disk = args.vault_disk.resolve(strict=True)
    if system_disk == vault_disk:
        parser.error("system and vault disks must be separate files")
    password_file = args.password_file.resolve(strict=True)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    password = password_file.read_bytes()
    if not password.strip():
        raise RuntimeError("empty guest sudo password file")
    if not SSH_KEY.is_file() or not KNOWN_HOSTS.is_file():
        raise RuntimeError("pinned SSH credentials for the disposable VM are missing")

    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", 2222)) == 0:
            raise RuntimeError("port 2222 is already in use; refusing to target an unknown VM")

    last_vm: QemuInstance | None = None
    try:
        for number in range(args.first_cycle, args.cycles + 1):
            log_path = output_dir / "qemu-last-boot.log"
            last_vm = start_vm(system_disk, vault_disk, log_path)
            wait_for_ssh(last_vm)
            result = privileged(f"python3 {GUEST_SCRIPT} cycle {number}", password)
            expected = f"AC12_CYCLE_READY cycle={number} verified_records={number}"
            if expected not in result.splitlines():
                raise RuntimeError(f"unexpected guest cycle result: {result}")
            time.sleep(0.25)
            hard_power_off(last_vm)
            last_vm.close()
            last_vm = None
            with (output_dir / "cycles.log").open("a", encoding="utf-8") as log:
                log.write(f"cycle={number} hard_off=SIGKILL verified_records={number}\n")
            if number % 5 == 0 or number == args.cycles:
                print(f"AC12 progress: {number}/{args.cycles} abrupt power-offs", flush=True)

        last_vm = start_vm(system_disk, vault_disk, output_dir / "qemu-final-boot.log")
        wait_for_ssh(last_vm)
        result = privileged(f"python3 {GUEST_SCRIPT} verify {args.cycles + 1}", password)
        expected = f"AC12_FINAL_OK verified_records={args.cycles + 1}"
        if expected not in result.splitlines():
            raise RuntimeError(f"final data verification failed: {result}")
        try:
            privileged("systemctl poweroff", password)
        except RuntimeError as exc:
            if "guest command failed (255)" not in str(exc):
                raise
        last_vm.process.wait(timeout=45)
        last_vm.close()
        last_vm = None
        print(f"AC12 preliminary QEMU fixture passed: {args.cycles} hard power-offs; {args.cycles + 1} records verified", flush=True)
    finally:
        if last_vm is not None:
            if last_vm.process.poll() is None:
                os.killpg(last_vm.process.pid, signal.SIGKILL)
                last_vm.process.wait(timeout=15)
            last_vm.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"AC12 fixture failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
