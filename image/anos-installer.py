#!/usr/bin/python3
"""ANOS UEFI USB installer — English text wizard.

Started only when the kernel command line contains `anos.installer=1`.
The user chooses a target partition (other partitions, including Windows, stay
untouched), confirms formatting, enters a PIN and an optional OpenCode key.
The installer writes an ext4 ANOS carrier and a systemd-boot UEFI entry.
"""

import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MOUNT = Path("/mnt/anos-installer")
LIVE_SLOTS = Path("/run/anos-firmware/ANOS/slots")
PUBLIC_KEY = "/etc/anos/firmware-release.pem"
PIN_RE = re.compile(r"[0-9]{10,32}")
MIN_INSTALL_BYTES = 10 * 1024 ** 3
BOOTLOADER = "/usr/lib/systemd/boot/efi/systemd-bootx64.efi"


def out(*args):
    return subprocess.check_output(args, text=True).strip()


def run(*args):
    subprocess.run(args, check=True)


def say(text=""):
    print(text, flush=True)


def ask(prompt, default=None):
    suffix = (" [%s]" % default) if default is not None else ""
    answer = input(prompt + suffix + ": ").strip()
    return answer or (default or "")


def lsblk():
    return json.loads(out("lsblk", "-J", "-b", "-o",
                         "NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINTS,MODEL,TRAN,PTTYPE"))


def targets():
    """Return selectable partitions (not the live install media)."""
    data = lsblk()
    live = set()
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            device = line.split()[0]
            if line.split()[1] in ("/", "/run/anos-firmware"):
                live.add(Path(device).resolve().name)
    except OSError:
        pass
    result = []
    for disk in data.get("blockdevices", []):
        children = disk.get("children", [])
        # Never offer any partition that belongs to the live installer medium:
        # its ESP is not necessarily mounted, so excluding only the mount point
        # leaks the medium's own EFI partition into the list.
        if any((child.get("name") or "") in live for child in children):
            continue
        for part in children:
            if part.get("type") != "part":
                continue
            name = part.get("name", "")
            if name in live:
                continue
            if part.get("mountpoints") and any(part["mountpoints"]):
                continue
            result.append({
                "path": part.get("path") or name,
                "name": name,
                "size": part.get("size", 0),
                "fstype": part.get("fstype") or "",
                "label": part.get("label") or "",
                "model": disk.get("model") or "",
            })
    return result


def gib(value):
    return "%.1f GiB" % (value / 1024 ** 3)


def choose_target(items):
    say("Available partitions (other partitions are not touched):")
    for i, item in enumerate(items, 1):
        say("  %d) %s  %s  %s  %s  [%s]" % (i, item["path"], gib(item["size"]),
                                          item["fstype"] or "no filesystem",
                                          item["label"] or "-", item["model"]))
    if not items:
        raise SystemExit("No usable partition found. Create a partition in the disk tool first.")
    while True:
        answer = ask("Select partition number", "1")
        try:
            return items[int(answer) - 1]
        except (ValueError, IndexError):
            say("Invalid selection.")


def confirm(target):
    say()
    say("WARNING: %s will be formatted to ext4." % target["path"])
    say("ALL DATA on that partition will be lost. Other partitions are kept.")
    return ask("Type YES to continue").upper() == "YES"


def read_pin():
    while True:
        first = getpass.getpass("Enter PIN (10-32 digits): ")
        if not PIN_RE.fullmatch(first):
            say("PIN must contain 10-32 decimal digits.")
            continue
        second = getpass.getpass("Repeat PIN: ")
        if first != second:
            say("PINs do not match.")
            continue
        return first


def read_key():
    say()
    say("OpenCode API key may be skipped: choose the free tier later in settings.")
    return getpass.getpass("OpenCode key (empty to skip): ").strip()


def _load_firmware_package():
    import importlib.util
    from importlib.machinery import SourceFileLoader
    candidates = []
    for name in os.listdir("/opt/anos/bin"):
        if "firmware" in name:
            candidates.append("/opt/anos/bin/" + name)
    candidates += ["/opt/anos/bin/firmware-package", "/opt/anos/bin/firmware-package.py"]
    for path in candidates:
        if not os.path.exists(path):
            continue
        loader = SourceFileLoader("anos_firmware_package", path)
        spec = importlib.util.spec_from_loader("anos_firmware_package", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module
    raise RuntimeError("firmware-package is missing")


def copy_current_slot(destination_slots):
    """Copy the active signed slot from the live media to the target carrier."""
    raw = Path("/proc/cmdline").read_text().split()
    generation = next((x.split("=", 1)[1] for x in raw if x.startswith("anos.generation=")), "")
    if not re.fullmatch(r"[a-f0-9]{64}", generation):
        raise RuntimeError("live ANOS generation is unknown")
    source = LIVE_SLOTS / generation
    if not source.is_dir():
        raise RuntimeError("live slot is missing: %s" % source)
    target = destination_slots / generation
    shutil.copytree(source, target, dirs_exist_ok=True)
    manifest = json.loads((target / "manifest.json").read_text())
    fw = _load_firmware_package()
    fw.verify_payload(target, manifest)
    (destination_slots / "boot.cfg").write_bytes(fw.boot_config(
        generation, None, manifest["files"]["root.ext4"]["sha256"], None))
    return generation, manifest["files"]["root.ext4"]["sha256"]


def write_loader(esp, carrier_uuid, generation, root_sha):
    """systemd-boot: copy kernel/initrd to ESP and add an entry for the target."""
    (esp / "EFI/ANOS").mkdir(parents=True, exist_ok=True)
    (esp / "ANOS").mkdir(parents=True, exist_ok=True)
    (esp / "loader/entries").mkdir(parents=True, exist_ok=True)
    boot = esp / "EFI/BOOT"
    boot.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BOOTLOADER, boot / "BOOTX64.EFI")
    shutil.copyfile(BOOTLOADER, esp / "EFI/ANOS/BOOTX64.EFI")
    slot = LIVE_SLOTS / generation
    for name in ("vmlinuz", "initrd.img"):
        shutil.copyfile(slot / name, esp / "ANOS" / name)
    options = (
        "ro systemd.volatile=state root=/dev/mapper/anos-root "
        "anos.generation=%s anos.firmware=1 anos.carrier=%s "
        "anos.root_sha256=%s console=tty0 console=ttyS0,115200"
        % (generation, carrier_uuid, root_sha)
    )
    (esp / "loader/loader.conf").write_text("default anos\n", encoding="utf-8")
    (esp / "loader/entries/anos.conf").write_text(
        "title ANOS\nlinux /ANOS/vmlinuz\ninitrd /ANOS/initrd.img\noptions %s\n" % options,
        encoding="utf-8")
    return "EFI/ANOS/BOOTX64.EFI"



def register_uefi_boot_entry(parent, esp_path, entry):
    """Add an NVRAM boot entry (best effort; EFI/BOOT fallback still works)."""
    if not Path("/sys/firmware/efi").exists():
        return
    tool = shutil.which("efibootmgr")
    if not tool:
        say("efibootmgr is unavailable; the EFI fallback path will be used.")
        return
    match = re.search(r"(\d+)$", esp_path)
    disk = parent.get("path") or ("/dev/" + parent.get("name", "")) if parent else ""
    if not match or not disk:
        say("Cannot determine the ESP disk for an NVRAM boot entry.")
        return
    result = subprocess.run(
        [tool, "--create", "--disk", disk, "--part", match.group(1),
         "--label", "ANOS", "--loader", "\\EFI\\ANOS\\BOOTX64.EFI"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
    )
    if result.returncode == 0:
        say("UEFI boot entry 'ANOS' registered in NVRAM.")
        show = subprocess.run([tool], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, check=False).stdout or result.stdout or ""
        number = re.search(r"^Boot([0-9A-Fa-f]{4})\*?\s+ANOS(?:\s|$)", show, re.M)
        order = re.search(r"^BootOrder:\s*([0-9A-Fa-f,]+)", show, re.M)
        if number and order:
            old = [x for x in order.group(1).split(",") if x and x.lower() != number.group(1).lower()]
            wanted = ",".join([number.group(1)] + old)
            changed = subprocess.run([tool, "--bootorder", wanted], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, check=False)
            if changed.returncode == 0:
                say("UEFI BootOrder: ANOS first.")
            else:
                say("Could not set UEFI BootOrder (non-fatal).")
    else:
        text = (result.stdout or "").strip().splitlines()
        say("Could not add the NVRAM boot entry: %s" % (text[-1] if text else "unknown error"))



def _kiosk_ids():
    import pwd
    try:
        entry = pwd.getpwnam("anos-kiosk")
        return entry.pw_uid, entry.pw_gid
    except KeyError:
        return 61000, 61000


def create_vault(carrier_root, pin, key):
    """Create a LUKS2 vault (same format as anos-vault.enroll) and store the key."""
    directory = carrier_root / "ANOS/session-vault"
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    vault = directory / "vault.luks"
    with open(vault, "xb") as stream:
        os.posix_fallocate(stream.fileno(), 0, 2 * 1024 ** 3)
    say("Creating the encrypted vault ...")
    subprocess.run(["cryptsetup", "luksFormat", "--type", "luks2", "--pbkdf", "argon2id",
                    "--pbkdf-memory", "262144", "--pbkdf-parallel", "2", "--batch-mode",
                    "--key-file", "-", str(vault)], input=pin.encode(), check=True, timeout=180)
    subprocess.run(["cryptsetup", "open", "--type", "luks2", "--key-file", "-", str(vault),
                    "anos-installer-vault"], input=pin.encode(), check=True, timeout=60)
    try:
        run("mkfs.ext4", "-q", "/dev/mapper/anos-installer-vault")
        with tempfile.TemporaryDirectory() as place:
            run("mount", "/dev/mapper/anos-installer-vault", place)
            try:
                data = Path(place) / "data"
                data.mkdir(mode=0o700)
                uid, gid = _kiosk_ids()
                os.chown(data, uid, gid)
                if key:
                    target = data / "provider.json"
                    target.write_text(json.dumps({"key": key}), encoding="utf-8")
                    os.chmod(target, 0o600)
                    os.chown(target, uid, gid)
                    say("OpenCode key stored in the vault.")
            finally:
                run("umount", place)
    finally:
        run("cryptsetup", "close", "anos-installer-vault")
    os.chmod(vault, 0o600)
    say("Vault created; the PIN will be required on first boot.")


def install(target, pin, key):
    """Perform a minimal UEFI install onto a selected, unmounted partition."""
    if int(target.get("size") or 0) < MIN_INSTALL_BYTES:
        say("This partition is too small: %.1f GiB, at least 10.0 GiB is required "
            "(two signed slots plus the 2 GiB vault). Choose a larger partition."
            % (int(target.get("size") or 0) / 1024 ** 3))
        return 1
    say("Formatting %s ..." % target["path"])
    run("mkfs.ext4", "-F", "-L", "ANOS", target["path"])
    carrier_uuid = out("blkid", "-p", "-s", "UUID", "-o", "value", target["path"])
    with tempfile.TemporaryDirectory() as work:
        mount = Path(work) / "carrier"
        mount.mkdir()
        run("mount", target["path"], str(mount))
        try:
            slots = mount / "ANOS/slots"
            slots.mkdir(parents=True, exist_ok=True)
            (mount / "ANOS/session-vault").mkdir(parents=True, exist_ok=True)
            say("Copying the signed ANOS slot ...")
            generation, root_sha = copy_current_slot(slots)
            say("Installed slot: %s" % generation)
            # Установочный носитель: ESP — первый vfat-раздел на том же диске,
            # если он уже есть; иначе установка продолжается без EFI-загрузчика.
            disks = lsblk().get("blockdevices", [])
            parent = next((d for d in disks for c in d.get("children", [])
                           if (c.get("path") or c.get("name")) == target["path"]), None)
            esp_path = None
            for child in (parent or {}).get("children", []):
                if (child.get("fstype") or "") in ("vfat", "fat", "fat32"):
                    esp_path = child.get("path") or child.get("name")
                    break
            if not esp_path:
                say("No EFI System Partition found. Install the bootloader manually.")
            else:
                esp_dir = Path(work) / "esp"
                esp_dir.mkdir()
                run("mount", esp_path, str(esp_dir))
                try:
                    entry = write_loader(esp_dir, carrier_uuid, generation, root_sha)
                    say("UEFI boot entry files: %s" % entry)
                    register_uefi_boot_entry(parent, esp_path, entry)
                finally:
                    run("umount", str(esp_dir))
            create_vault(mount, pin, key)
            say("Installation complete. Remove the USB stick and reboot.")
        finally:
            run("umount", str(mount))
    return 0


def main():
    say("ANOS installer — English wizard")
    say("UEFI x86-64 computer; the screen is a text console.")
    selected = choose_target(targets())
    if not confirm(selected):
        say("Cancelled.")
        return 1
    pin = read_pin()
    key = read_key()
    say()
    say("Installing to %s ..." % selected["path"])
    return install(selected, pin, key)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\nCancelled.")
        sys.exit(1)
    except subprocess.CalledProcessError as error:
        print("Command failed: %s" % error, file=sys.stderr)
        sys.exit(1)
