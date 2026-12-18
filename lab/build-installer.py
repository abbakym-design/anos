#!/usr/bin/python3
"""Build a bootable UEFI installer raw image from a signed ANOS slot package.

Run on a Linux build host with util-linux, dosfstools, e2fsprogs, sgdisk, and
systemd-boot (systemd-bootx64.efi). Produces a GPT image that boots to the
English text installer: systemd-boot on an ESP, plus an ext4 ANOS carrier.

Usage:
    lab/build-installer.py --package image/out/anos-acer-ab-v55 \
        --public-key lab/.../release-public.pem --output image/out/anos-installer-v55.raw
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SIZE_DEFAULT = 4 * 1024 ** 3 + 256 * 1024 ** 2
ESP_SECTORS = 524288  # 256 MiB


def run(*args):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(args, check=True)


def verify(package, public_key):
    fw = Path(__file__).resolve().parent.parent / "image" / "firmware-package.py"
    run(sys.executable, str(fw), "verify", str(package), str(public_key))


def build(package, public_key, output, size):
    package = Path(package).resolve()
    output = Path(output).resolve()
    if output.exists():
        raise SystemExit("output exists: %s" % output)
    verify(package, public_key)
    manifest_bytes = (package / "manifest.json").read_bytes()
    generation = hashlib.sha256(manifest_bytes).hexdigest()
    manifest = json.loads(manifest_bytes)
    root_sha = manifest["files"]["root.ext4"]["sha256"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "wb") as stream:
        stream.truncate(size)

    run("sgdisk", "--clear", "--set-alignment=2048",
        "--new=1:0:+" + str(ESP_SECTORS * 512 // 1024 // 1024) + "M",
        "--typecode=1:EF00", "--change-name=1:ANOS ESP",
        "--new=2:0:0", "--typecode=2:8300", "--change-name=2:ANOS",
        str(output))

    loop = subprocess.check_output(["losetup", "--find", "--show", "--partscan", str(output)],
                                   text=True).strip()
    try:
        p1 = Path(loop + "p1") if Path(loop + "p1").exists() else Path(loop + "1")
        p2 = Path(loop + "p2") if Path(loop + "p2").exists() else Path(loop + "2")
        run("mkfs.fat", "-F", "32", "-n", "ANOSESP", str(p1))
        with tempfile.TemporaryDirectory(prefix="anos-installer-") as work:
            work = Path(work)
            esp = work / "esp"
            esp.mkdir()
            mnt_esp = work / "esp-mnt"
            mnt_esp.mkdir()
            run("mount", "-o", "utf8", str(p1), str(mnt_esp))
            try:
                (mnt_esp / "EFI/BOOT").mkdir(parents=True, exist_ok=True)
                (mnt_esp / "loader/entries").mkdir(parents=True, exist_ok=True)
                (mnt_esp / "ANOS").mkdir(parents=True, exist_ok=True)
                boot_efi = Path("/usr/lib/systemd/boot/efi/systemd-bootx64.efi")
                if not boot_efi.exists():
                    raise SystemExit("systemd-bootx64.efi not found; install systemd-boot")
                shutil.copyfile(boot_efi, mnt_esp / "EFI/BOOT/BOOTX64.EFI")
                for name in ("vmlinuz", "initrd.img"):
                    shutil.copyfile(package / name, mnt_esp / "ANOS" / name)

                tree = work / "carrier-tree"
                slots = tree / "ANOS/slots"
                slot = slots / generation
                slot.mkdir(parents=True)
                for name in ("manifest.json", "manifest.sig", "vmlinuz", "initrd.img", "root.ext4"):
                    try:
                        os.link(package / name, slot / name)
                    except OSError:
                        shutil.copyfile(package / name, slot / name)
                (tree / "ANOS/session-vault").mkdir(parents=True)

                import importlib.util
                spec = importlib.util.spec_from_file_location(
                    "fw", Path(__file__).resolve().parent.parent / "image/firmware-package.py")
                fw = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(fw)
                (slots / "boot.cfg").write_bytes(
                    fw.boot_config(generation, None, root_sha, None))

                # After mkfs.ext4 we learn the filesystem UUID; the ESP entry needs it.
                # Create ext4 from the tree first, then write loader files.
                run("mkfs.ext4", "-q", "-L", "ANOS", "-d", str(tree), str(p2))
                uuid = subprocess.check_output(["blkid", "-p", "-s", "UUID", "-o", "value", str(p2)],
                                                text=True).strip()
                options = (
                    "ro systemd.volatile=state root=/dev/mapper/anos-root "
                    "anos.generation=%s anos.firmware=1 anos.carrier=%s "
                    "anos.root_sha256=%s console=tty0 console=ttyS0,115200 "
                    "anos.installer=1" % (generation, uuid, root_sha))
                (mnt_esp / "loader/loader.conf").write_text("default anos\n")
                (mnt_esp / "loader/entries/anos.conf").write_text(
                    "title ANOS Installer\nlinux /ANOS/vmlinuz\ninitrd /ANOS/initrd.img\n"
                    "options %s\n" % options)
            finally:
                run("umount", str(mnt_esp))
    finally:
        run("losetup", "-d", loop)
    print("Built:", output)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--package", required=True)
    p.add_argument("--public-key", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--size", type=int, default=SIZE_DEFAULT)
    args = p.parse_args(argv[1:])
    build(args.package, args.public_key, args.output, args.size)


if __name__ == "__main__":
    main(sys.argv)
