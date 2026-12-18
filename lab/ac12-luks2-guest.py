#!/usr/bin/env python3
"""Preliminary AC-12 fixture for a disposable Debian QEMU guest."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


DEVICE = Path("/dev/vdb")
MAPPER = "ac12vault"
MAPPED_DEVICE = Path("/dev/mapper") / MAPPER
MOUNT = Path("/mnt/ac12-vault")
KEY = Path("/root/ac12-test-key")
MANIFEST = "manifest.jsonl"
DATA_DIR = "committed"
PAYLOAD_SIZE = 1024 * 1024
LOAD_SIZE = 16 * 1024 * 1024
LOAD_BLOCK = 4096


def run(*args: str, quiet: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        check=True,
        text=True,
        stdout=subprocess.DEVNULL if quiet else None,
        stderr=subprocess.PIPE,
    )


def cryptsetup() -> str:
    return shutil.which("cryptsetup") or "/usr/sbin/cryptsetup"


def open_vault() -> None:
    if not KEY.is_file() or KEY.stat().st_mode & 0o077:
        raise RuntimeError("test key missing or permissions are too broad")
    if not MAPPED_DEVICE.exists():
        run(cryptsetup(), "open", "--key-file", str(KEY), str(DEVICE), MAPPER)
    MOUNT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if subprocess.run(["mountpoint", "-q", str(MOUNT)]).returncode != 0:
        run("mount", "-t", "ext4", "-o", "noatime", str(MAPPED_DEVICE), str(MOUNT))


def close_vault() -> None:
    if subprocess.run(["mountpoint", "-q", str(MOUNT)]).returncode == 0:
        run("umount", str(MOUNT))
    if MAPPED_DEVICE.exists():
        run(cryptsetup(), "close", MAPPER)


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def add_payload(cycle: int) -> None:
    root = MOUNT
    data_dir = root / DATA_DIR
    data_dir.mkdir(mode=0o700, exist_ok=True)
    payload = os.urandom(PAYLOAD_SIZE)
    digest = hashlib.sha256(payload).hexdigest()
    final = data_dir / f"payload-{cycle:03d}.bin"
    temporary = data_dir / f".pending-{cycle:03d}-{os.getpid()}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    os.replace(temporary, final)
    fsync_dir(data_dir)

    entry = {"cycle": cycle, "file": final.name, "bytes": PAYLOAD_SIZE, "sha256": digest}
    manifest = root / MANIFEST
    fd = os.open(manifest, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, (json.dumps(entry, separators=(",", ":")) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    fsync_dir(root)


def verify_payloads(expected_count: int) -> int:
    manifest = MOUNT / MANIFEST
    entries = [json.loads(line) for line in manifest.read_text().splitlines() if line]
    if len(entries) != expected_count:
        raise RuntimeError(f"expected {expected_count} committed records, found {len(entries)}")
    for expected_cycle, entry in enumerate(entries, start=0):
        if entry["cycle"] != expected_cycle:
            raise RuntimeError(f"manifest sequence error at record {expected_cycle}")
        path = MOUNT / DATA_DIR / entry["file"]
        if path.stat().st_size != entry["bytes"]:
            raise RuntimeError(f"size mismatch in record {expected_cycle}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise RuntimeError(f"checksum mismatch in record {expected_cycle}")
    return len(entries)


def initialize() -> None:
    if not KEY.is_file() or KEY.stat().st_mode & 0o077:
        raise RuntimeError("test key missing or permissions are too broad")
    is_luks = subprocess.run([cryptsetup(), "isLuks", str(DEVICE)]).returncode == 0
    if is_luks:
        raise RuntimeError("refusing to format an already initialized test device")
    run(cryptsetup(), "luksFormat", "--type", "luks2", "--batch-mode", "--key-file", str(KEY), str(DEVICE))
    run(cryptsetup(), "open", "--key-file", str(KEY), str(DEVICE), MAPPER)
    try:
        run("mkfs.ext4", "-F", "-L", "AC12-TEST", str(MAPPED_DEVICE))
        MOUNT.mkdir(mode=0o700, parents=True, exist_ok=True)
        run("mount", "-t", "ext4", "-o", "noatime", str(MAPPED_DEVICE), str(MOUNT))
        (MOUNT / DATA_DIR).mkdir(mode=0o700)
        seed = os.urandom(PAYLOAD_SIZE)
        digest = hashlib.sha256(seed).hexdigest()
        seed_path = MOUNT / DATA_DIR / "payload-000.bin"
        with seed_path.open("xb") as stream:
            stream.write(seed)
            stream.flush()
            os.fsync(stream.fileno())
        fsync_dir(MOUNT / DATA_DIR)
        entry = {"cycle": 0, "file": seed_path.name, "bytes": PAYLOAD_SIZE, "sha256": digest}
        fd = os.open(MOUNT / MANIFEST, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, (json.dumps(entry, separators=(",", ":")) + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        fsync_dir(MOUNT)
        verify_payloads(1)
    finally:
        close_vault()
    print("AC12_TEST_VOLUME_READY format=LUKS2 filesystem=ext4 records=1")


def start_load() -> None:
    load_file = MOUNT / "write-load.bin"
    if load_file.exists() and load_file.stat().st_size != LOAD_SIZE:
        raise RuntimeError("load file has unexpected size")
    fd = os.open(load_file, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.ftruncate(fd, LOAD_SIZE)
        os.fsync(fd)
    finally:
        os.close(fd)
    process = subprocess.Popen(
        [sys.executable, __file__, "load"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    Path("/run/ac12-load.pid").write_text(f"{process.pid}\n")


def load() -> None:
    path = MOUNT / "write-load.bin"
    fd = os.open(path, os.O_RDWR)
    block_number = 0
    try:
        while True:
            payload = os.urandom(LOAD_BLOCK)
            os.pwrite(fd, payload, (block_number % (LOAD_SIZE // LOAD_BLOCK)) * LOAD_BLOCK)
            os.fsync(fd)
            block_number += 1
            time.sleep(0.02)
    finally:
        os.close(fd)


def cycle(number: int) -> None:
    if number < 1:
        raise ValueError("cycle number must be positive")
    open_vault()
    verified = verify_payloads(number)
    add_payload(number)
    start_load()
    print(f"AC12_CYCLE_READY cycle={number} verified_records={verified}", flush=True)


def final_verify(expected: int) -> None:
    open_vault()
    verified = verify_payloads(expected)
    os.statvfs(MOUNT)
    close_vault()
    print(f"AC12_FINAL_OK verified_records={verified}")


def main() -> None:
    if os.geteuid() != 0:
        raise SystemExit("must run as root")
    if sys.argv[1:] == ["initialize"]:
        initialize()
    elif len(sys.argv) == 2 and sys.argv[1] == "load":
        load()
    elif len(sys.argv) == 3 and sys.argv[1] == "cycle":
        cycle(int(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "verify":
        final_verify(int(sys.argv[2]))
    else:
        raise SystemExit("usage: ac12-luks2-guest.py initialize|cycle N|verify N|load")


if __name__ == "__main__":
    main()
