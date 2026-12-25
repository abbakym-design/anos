#!/usr/bin/python3
"""ANOS UEFI USB installer — English text wizard.

Started only when the kernel command line contains `anos.installer=1`.
The user chooses a whole disk (Quick) or a partition (Advanced), confirms formatting, enters a PIN and an optional OpenCode key.
The installer writes an ext4 ANOS carrier and a systemd-boot UEFI entry.
"""

import getpass
import json
import os
import pty
import select
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MOUNT = Path("/mnt/anos-installer")
LIVE_SLOTS = Path("/run/anos-firmware/ANOS/slots")
PUBLIC_KEY = "/etc/anos/firmware-release.pem"
PIN_RE = re.compile(r"[0-9]{10,32}")
MIN_INSTALL_BYTES = 10 * 1024 ** 3
ESP_BYTES = 512 * 1024 ** 2
FREE_MIN_BYTES = 11 * 1024 ** 3
SECTOR_BYTES = 512
ALIGN_SECTORS = 2048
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
                         "NAME,PATH,TYPE,SIZE,START,FSTYPE,LABEL,MOUNTPOINTS,MODEL,TRAN,PTTYPE"))


def assemble_raids():
    """Assemble Linux-visible RAID arrays (e.g. Intel IMSM / S5 RAID0)."""
    mdadm = "/usr/sbin/mdadm"
    if not Path(mdadm).exists():
        return
    result = subprocess.run([mdadm, "--assemble", "--scan", "--run"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    text = (result.stdout or "").strip()
    if result.returncode and text and "no arrays found" not in text.lower():
        say("RAID assembly: " + text[-500:])
    try:
        subprocess.run(["udevadm", "settle", "--timeout=20"], timeout=25,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    # An md array can be active while its partition children have not been
    # added yet (no udev change event / BLKRRPART has not run).  Ask partx.
    for sysdev in sorted(Path("/sys/block").glob("md*")):
        dev = "/dev/" + sysdev.name
        for flag in ("-a", "-u"):
            try:
                subprocess.run(["partx", flag, dev], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=20)
            except (OSError, subprocess.TimeoutExpired):
                pass
    time.sleep(1)


def _diag_cmd(argv, timeout=20):
    try:
        result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=timeout)
        return "$ %s\nrc=%s\n%s\n" % (" ".join(argv), result.returncode,
                                      (result.stdout or "").strip())
    except (OSError, subprocess.TimeoutExpired) as error:
        return "$ %s\nERROR: %s\n" % (" ".join(argv), error)


def _save_diag_to_live_esp(filename, text):
    """Write text onto the FAT ESP of the live USB installer. Return (where, reason)."""
    try:
        mounts = Path("/proc/mounts").read_text().splitlines()
    except OSError:
        return None, "cannot read /proc/mounts"
    source = None
    for line in mounts:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "/run/anos-firmware":
            source = parts[0]
            break
    if not source:
        return None, "no /run/anos-firmware in /proc/mounts"
    try:
        source = str(Path(source).resolve())
    except OSError:
        return None, "cannot resolve " + source
    esp = None
    for disk in lsblk().get("blockdevices", []):
        children = disk.get("children", []) or []
        if any((c.get("path") or "") == source for c in children):
            for child in children:
                if (child.get("fstype") or "").lower() in ("vfat", "fat", "fat32"):
                    esp = child.get("path") or ("/dev/" + child.get("name", ""))
                    break
            break
    if not esp:
        return None, "no vfat sibling for " + source
    place = tempfile.mkdtemp(prefix="anos-diag-", dir="/run")
    mounted = False
    try:
        mount = subprocess.run(["mount", "-o", "rw", esp, place], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, timeout=20)
        if mount.returncode:
            return None, "mount %s rc=%s: %s" % (esp, mount.returncode,
                                                  (mount.stdout or "").strip()[-300:])
        mounted = True
        target = Path(place) / filename
        target.write_text(text, encoding="utf-8")
        with target.open("rb") as f:
            os.fsync(f.fileno())
        return esp + " → " + filename, ""
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, "write error: %s" % error
    finally:
        if mounted:
            subprocess.run(["umount", place], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20)
        try:
            os.rmdir(place)
        except OSError:
            pass


def _save_diag_to_live_carrier(filename, text):
    """Fallback: write onto the ext4 carrier mounted at /run/anos-firmware."""
    try:
        mount = subprocess.run(["mount", "-o", "remount,rw", "/run/anos-firmware"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, timeout=20)
        if mount.returncode:
            return None, "remount rc=%s: %s" % (mount.returncode, (mount.stdout or "").strip()[-200:])
        target = Path("/run/anos-firmware") / filename
        target.write_text(text, encoding="utf-8")
        with target.open("rb") as f:
            os.fsync(f.fileno())
        return target, ""
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)


def storage_diagnostics():
    """Collect full storage diagnostics and save them on the live USB ESP.

    Screen scrollback is not reliably available on the Aspire S5, so the
    file is the primary interface: ANOS-DIAG.TXT at the root of the FAT ESP.
    """
    say()
    say("=== Storage diagnostics ===")
    lines = ["ANOS installer storage diagnostics", time.strftime("%Y-%m-%d %H:%M:%S %Z")]
    try:
        lines.append("cmdline: " + Path("/proc/cmdline").read_text().strip())
    except OSError:
        pass
    lines.append(_diag_cmd(["lsblk", "-a", "-b", "-o",
                            "NAME,MAJ:MIN,SIZE,TYPE,FSTYPE,MOUNTPOINTS,PTTYPE"]))
    for proc in ("/proc/mdstat", "/proc/partitions"):
        try:
            lines.append("--- %s ---\n%s" % (proc, Path(proc).read_text().strip()))
        except OSError:
            pass
    lines.append("--- /dev/md* ---\n" + "\n".join(str(p) for p in sorted(Path("/dev").glob("md*"))))
    lines.append("--- /sys/block ---\n" + " ".join(sorted(p.name for p in Path("/sys/block").glob("*"))))
    mdadm = "/usr/sbin/mdadm"
    if Path(mdadm).exists():
        lines.append(_diag_cmd([mdadm, "--assemble", "--scan", "--run", "--verbose"], 30))
        lines.append(_diag_cmd([mdadm, "--detail-platform"], 30))
        lines.append(_diag_cmd([mdadm, "--detail", "--scan"], 30))
        for dev in ("/dev/md/imsm0", "/dev/md127", "/dev/md126"):
            if Path(dev).exists():
                lines.append(_diag_cmd([mdadm, "--detail", dev], 30))
        for dev in ("/dev/sda", "/dev/sdb"):
            if Path(dev).exists():
                lines.append(_diag_cmd([mdadm, "--examine", dev], 30))
    try:
        dmesg = subprocess.run(["dmesg"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, timeout=15).stdout.splitlines()
        lines.append("--- dmesg (last 500 lines) ---\n" + "\n".join(dmesg[-500:]))
    except (OSError, subprocess.TimeoutExpired) as error:
        lines.append("dmesg: %s" % error)
    log = "\n\n".join(lines) + "\n"
    where, reason = _save_diag_to_live_esp("ANOS-DIAG.TXT", log)
    if where:
        say("Diagnostics saved to USB ESP: %s" % where)
    else:
        say("Could not write to USB ESP: %s" % reason[:400])
        car, creason = _save_diag_to_live_carrier("ANOS-DIAG.TXT", log)
        if car:
            say("Diagnostics saved to carrier: %s" % car)
        else:
            say("Could not write to carrier either: %s" % creason[:300])
    say("Power off the S5, return the USB stick to the Mac (ANOS-DIAG.TXT).")
    say("=== End storage diagnostics ===")


def _walk_blockdevices(devices, parent=None):
    """Yield (blockdevice, parent) recursively (md126pN is nested under sda→md126)."""
    for device in devices or []:
        yield device, parent
        yield from _walk_blockdevices(device.get("children", []) or [], device)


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
    seen = set()
    for disk in data.get("blockdevices", []):
        descendants = list(_walk_blockdevices([disk]))
        # Never offer any partition that belongs to the live installer medium:
        # its ESP is not necessarily mounted, so excluding only the mount point
        # leaks the medium's own EFI partition into the list.
        if any((dev.get("name") or "") in live for dev, _ in descendants):
            continue
        for part, _parent in descendants:
            if part.get("type") != "part":
                continue
            name = part.get("name", "")
            path = part.get("path") or name
            if name in live or path in seen:
                continue
            if part.get("mountpoints") and any(part["mountpoints"]):
                continue
            seen.add(path)
            result.append({
                "path": path,
                "name": name,
                "size": part.get("size", 0),
                "fstype": part.get("fstype") or "",
                "label": part.get("label") or "",
                "model": disk.get("model") or "",
            })
    return result


def gib(value):
    return "%.1f GiB" % (value / 1024 ** 3)


def parse_parted_free(text):
    """Return free intervals from `parted -m ... unit s print free`.

    Each returned start/end is an inclusive 512-byte sector range.
    """
    regions = []
    for line in text.splitlines():
        fields = line.rstrip(";").split(":")
        if len(fields) < 5 or fields[4].strip() != "free":
            continue
        try:
            start = int(fields[1].rstrip("s"))
            end = int(fields[2].rstrip("s"))
            size = int(fields[3].rstrip("s")) * SECTOR_BYTES
        except ValueError:
            continue
        regions.append({"start": start, "end": end, "size": size})
    return regions


def plan_free_space(start, end):
    """Plan a 512 MiB dedicated ESP + a >=10 GiB carrier in one free range.

    Returns inclusive sector bounds aligned to 1 MiB, or None if too small.
    """
    aligned = ((int(start) + ALIGN_SECTORS - 1) // ALIGN_SECTORS) * ALIGN_SECTORS
    end = int(end)
    if (end - aligned + 1) * SECTOR_BYTES < FREE_MIN_BYTES:
        return None
    esp_sectors = ESP_BYTES // SECTOR_BYTES
    carrier_start = aligned + esp_sectors
    carrier_sectors = end - carrier_start + 1
    if carrier_sectors * SECTOR_BYTES < MIN_INSTALL_BYTES:
        return None
    if (carrier_start + carrier_sectors - 1) * SECTOR_BYTES > (end + 1) * SECTOR_BYTES:
        return None
    return {
        "start": aligned, "end": end,
        "esp_start": aligned, "esp_end": carrier_start - 1,
        "carrier_start": carrier_start, "carrier_end": end,
        "esp_size": ESP_BYTES, "carrier_size": carrier_sectors * SECTOR_BYTES,
    }


def _live_devices():
    live = set()
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[1] in ("/", "/run/anos-firmware"):
                live.add(Path(fields[0]).resolve().name)
    except OSError:
        pass
    return live


def free_spaces():
    """List unused ranges big enough for ANOS on all non-live disks/arrays."""
    try:
        data = lsblk()
    except (OSError, subprocess.CalledProcessError, ValueError):
        return []
    live = _live_devices()
    candidates = {}
    for top in data.get("blockdevices", []):
        descendants = list(_walk_blockdevices([top]))
        if any((dev.get("name") or "") in live for dev, _ in descendants):
            continue
        for dev, parent in descendants:
            path = dev.get("path") or ("/dev/" + dev.get("name", ""))
            if not path or (dev.get("name") or "").startswith(("zram", "loop", "ram")):
                continue
            has_parts = any((child.get("type") == "part")
                            for child in dev.get("children") or [])
            if dev is not top and not has_parts:
                continue
            if dev is top and dev.get("type") == "disk" and not has_parts:
                # Entirely unpartitioned disks belong to Quick install.
                continue
            if dev.get("type") == "part":
                continue
            candidates.setdefault(path, {"model": top.get("model") or dev.get("model") or ""})
    regions = []
    for path, info in candidates.items():
        result = subprocess.run(
            ["/usr/sbin/parted", "-m", "-s", path, "unit", "s", "print", "free"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode:
            continue
        for region in parse_parted_free(result.stdout):
            plan = plan_free_space(region["start"], region["end"])
            if plan:
                regions.append(dict(region, path=path, model=info.get("model") or "",
                                    plan=plan))
    return regions


def choose_free_space():
    regions = free_spaces()
    say("Free (unallocated) space — an ANOS ESP and carrier will be added there.")
    if not regions:
        say("No unallocated region of at least 11 GiB was found. In Windows"
            " Disk Management leave 12 GiB unpartitioned (do not create a volume).")
        return None
    for i, region in enumerate(regions, 1):
        say("  %d) %s  %s  %s" % (i, region["path"], gib(region["size"]),
                                  region.get("model") or "-"))
    while True:
        answer = ask("Select free-space number (empty = back)", "")
        if not answer:
            return None
        try:
            return menu_item(regions, answer)
        except (ValueError, IndexError):
            say("Invalid selection.")


def _parted_number(diskpath, start):
    result = subprocess.run(
        ["/usr/sbin/parted", "-m", "-s", diskpath, "unit", "s", "print"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        return None
    for line in result.stdout.splitlines():
        fields = line.rstrip(";").split(":")
        if len(fields) < 5 or fields[4].strip() == "free":
            continue
        if fields[1].strip() == ("%ds" % start):
            try:
                return int(fields[0])
            except ValueError:
                return None
    return None


def create_free_space(region):
    """Create the dedicated ESP and carrier in a chosen unused range."""
    diskpath = region["path"]
    plan = region["plan"]
    say("Creating ANOS ESP (512 MiB) and ANOS partition in the free space on %s ..."
        % diskpath)
    first = subprocess.run(
        ["/usr/sbin/parted", "-s", diskpath, "unit", "s", "mkpart", "ANOS_ESP",
         "fat32", "%ds" % plan["esp_start"], "%ds" % plan["esp_end"]],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    say((first.stdout or "").rstrip()[-500:])
    if first.returncode:
        say("Could not create the ANOS ESP. Nothing else was changed.")
        return None
    number = _parted_number(diskpath, plan["esp_start"])
    if number is not None:
        flagged = subprocess.run(
            ["/usr/sbin/parted", "-s", diskpath, "set", str(number), "esp", "on"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if flagged.returncode:
            say("The ESP was created, but its GPT esp flag could not be set: %s"
                % ((flagged.stdout or "").strip()[-300:] or "parted failed"))
            return None
    else:
        say("The ESP was created, but its partition number could not be determined.")
        return None
    second = subprocess.run(
        ["/usr/sbin/parted", "-s", diskpath, "unit", "s", "mkpart", "ANOS",
         "ext4", "%ds" % plan["carrier_start"], "%ds" % plan["carrier_end"]],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    say((second.stdout or "").rstrip()[-500:])
    if second.returncode:
        say("ESP was created but the ANOS partition failed. Check the free space"
            " and retry; existing partitions are unchanged.")
        return None
    for command in (["/usr/sbin/partprobe", diskpath], ["/usr/bin/partx", "-u", diskpath]):
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["udevadm", "settle", "--timeout=20"], timeout=25,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    data = lsblk()
    disk = next((dev for top in data.get("blockdevices", [])
                 for dev, _parent in _walk_blockdevices([top])
                 if dev.get("path") == diskpath), None)
    parts = ([p for p, _ in _walk_blockdevices([disk]) if p.get("type") == "part"]
             if disk else [])
    esp = next((p for p in parts if p.get("start") == plan["esp_start"]), None)
    carrier = next((p for p in parts if p.get("start") == plan["carrier_start"]), None)
    if not esp or not carrier:
        say("Partitioning was created, but new partitions were not visible after reread.")
        return None
    try:
        run("/usr/sbin/mkfs.vfat", "-F", "32", "-n", "ANOSESP", esp["path"])
    except (OSError, subprocess.CalledProcessError) as error:
        say("The ESP partition exists, but mkfs.vfat failed: %s" % error)
        return None
    say("New ANOS ESP: %s; ANOS carrier: %s" % (esp["path"], carrier["path"]))
    result = dict(carrier)
    result["model"] = region.get("model") or ""
    result["fstype"] = "ext4"
    return result


def confirm_free_space(region):
    say()
    say("WARNING: free space on %s will be used for ANOS. Existing partitions are NOT changed."
        % region["path"])
    say("ANOS ESP 512 MiB + ANOS carrier %s will be created in unallocated space."
        % gib(region["plan"]["carrier_size"]))
    return ask("Type CREATE to continue").upper() == "CREATE"


def shrink_plan(start, count, free_gib):
    """Plan an NTFS shrink: return (new_start_sector, new_count_sectors, old_end_sector).

    The new partition start is aligned down to a 1 MiB boundary.  At least
    free_gib GiB is freed (possibly up to ~1 MiB more because of alignment).
    """
    sectors = int(free_gib) * 1024 ** 3 // 512
    new_start = (start + count - sectors) // 2048 * 2048
    if new_start <= start:
        raise ValueError("not enough space on the partition")
    return new_start, new_start - start, start + count - 1


def _parted_resizepart(diskpath, number, end_sector):
    """parted resizepart warns ("are you sure?") even with --script: it answers
    that YES/NO exception with UNHANDLED.  Run it under a PTY and answer Yes.
    Returns (rc, output, answered).
    """
    argv = ["/usr/sbin/parted", diskpath, "unit", "s", "resizepart",
            str(number), str(end_sector) + "s"]
    master, slave = pty.openpty()
    proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave)
    os.close(slave)
    data = bytearray()
    answered = False
    deadline = time.time() + 180
    try:
        while True:
            ready, _, _ = select.select([master], [], [], 1.0)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    chunk = b""
                if not chunk:
                    break
                data.extend(chunk)
                if not answered and b"are you sure" in bytes(data).lower():
                    os.write(master, b"Yes\n")
                    answered = True
            if time.time() > deadline:
                proc.kill()
                break
            if proc.poll() is not None and not ready:
                break
    finally:
        os.close(master)
    rc = proc.wait()
    return rc, bytes(data).decode("utf-8", "replace"), answered


def _disk_parent(item):
    for dev, parent in _walk_blockdevices(lsblk().get("blockdevices", [])):
        if (dev.get("path") or dev.get("name")) == item["path"]:
            return parent
    return None


def menu_item(items, answer):
    if not answer.isascii() or not answer.isdecimal():
        raise ValueError("Invalid selection")
    number = int(answer)
    if not 1 <= number <= len(items):
        raise ValueError("Selection out of range")
    return items[number - 1]


def disk_tools(items):
    """Guided live shrink of an unmounted NTFS partition (e.g. Windows C:)."""
    say()
    say("Disk tools: shrink an NTFS partition to free space for ANOS.")
    ntfs = [i for i in items if (i.get("fstype") or "").lower() == "ntfs"]
    if not ntfs:
        say("No unmounted NTFS partitions found.")
        return
    for i, item in enumerate(ntfs, 1):
        say("  %d) %s  %s  %s" % (i, item["path"], gib(item["size"]),
                                  item["label"] or "-"))
    while True:
        answer = ask("Select NTFS partition to shrink (empty = cancel)", "")
        if not answer:
            return
        try:
            chosen = menu_item(ntfs, answer)
            break
        except (ValueError, IndexError):
            say("Invalid selection.")
    disk = _disk_parent(chosen)
    if not disk:
        say("Cannot determine the parent disk.")
        return
    diskpath = disk.get("path") or ("/dev/" + disk.get("name", ""))
    name = chosen.get("name", "")
    suffix = re.search(r"(\d+)$", name)
    if not suffix:
        say("Cannot determine the partition number for %s." % chosen["path"])
        return
    try:
        base = Path("/sys/class/block") / name
        start = int((base / "start").read_text())
        count = int((base / "size").read_text())
    except (OSError, ValueError):
        say("Cannot read partition geometry for %s." % chosen["path"])
        return
    info = subprocess.run(["/usr/sbin/ntfsresize", "--info", "--force",
                           "--no-progress-bar", chosen["path"]],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True)
    say(info.stdout.rstrip())
    if info.returncode:
        say("ntfsresize cannot work with this partition. Nothing changed.")
        return
    match = re.search(r"You might resize at (\d+) bytes", info.stdout)
    if not match:
        say("Could not determine the minimum NTFS size. Nothing changed.")
        return
    min_bytes = int(match.group(1))
    while True:
        try:
            free_gib = int(ask("GiB to free for ANOS (at least 11)", "12"))
        except ValueError:
            say("Enter an integer number of GiB.")
            continue
        try:
            new_start, new_count, old_end = shrink_plan(start, count, free_gib)
        except ValueError:
            say("Not enough space on the partition.")
            continue
        new_bytes = new_count * 512
        if new_bytes < MIN_INSTALL_BYTES:
            say("ANOS needs a partition of at least 10 GiB.")
            continue
        break
    if new_bytes < min_bytes:
        say("The NTFS volume cannot shrink that far (need at least %.1f GiB)."
            % (min_bytes / 1024 ** 3))
        return
    say("This shrinks %s: %s -> %s; frees %s." % (
        chosen["path"], gib(count * 512), gib(new_bytes),
        gib((count - new_count) * 512)))
    if ask("Type SHRINK to continue").upper() != "SHRINK":
        say("Cancelled. Nothing changed.")
        return
    for extra in (["--no-action"], []):
        args = ["/usr/sbin/ntfsresize", *extra, "--force", "--no-progress-bar",
                "--size", str(new_bytes), chosen["path"]]
        result = subprocess.run(args, input="y\n", stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        say(result.stdout.rstrip())
        if result.returncode:
            say("ntfsresize failed. The disk was not changed by this step.")
            return
    p1rc, p1out, p1yes = _parted_resizepart(diskpath, suffix.group(1),
                                             new_start - 1)
    say(p1out.rstrip())
    if p1rc:
        say("ntfsresize succeeded but the partition table could not be changed "
            "(rc=%s, confirmed=%s). Power off and retry with the fixed image."
            % (p1rc, p1yes))
        return
    p2 = subprocess.run(["/usr/sbin/parted", "-s", diskpath, "unit", "s",
                         "mkpart", "ANOS", "ext4", str(new_start) + "s",
                         str(old_end) + "s"],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    say(p2.stdout.rstrip())
    if p2.returncode:
        say("Partition table was resized, but creating the ANOS partition failed. "
            "Run parted by hand: " + diskpath + " print free")
        return
    subprocess.run(["/usr/sbin/partprobe", diskpath], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    subprocess.run(["/usr/bin/partx", "-u", diskpath], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    time.sleep(1)
    say("Shrink complete. A new ANOS partition was created; select it in the list.")


def prepare_anos_esp(items):
    """Format a selected (large enough) partition FAT32 and flag it ESP.

    Needed when the existing Windows ESP is too small for kernel + initrd.
    The partition contents are destroyed; the user must confirm.
    """
    say()
    say("Prepare a dedicated ANOS ESP (a FAT32 boot partition). "
        "The chosen partition is FORMATTED and all its data is lost.")
    for i, item in enumerate(items, 1):
        say("  %d) %s  %s  %s  %s" % (i, item["path"], gib(item["size"]),
                                      item["fstype"] or "no filesystem",
                                      item["label"] or "-"))
    while True:
        answer = ask("Select partition for ANOS ESP (empty = cancel)", "")
        if not answer:
            return
        try:
            chosen = menu_item(items, answer)
            break
        except (ValueError, IndexError):
            say("Invalid selection.")
    if int(chosen.get("size") or 0) < 300 * 1024 * 1024:
        say("That partition is too small for an ANOS ESP (need at least 300 MiB).")
        return
    if ask("Type FORMAT to continue").upper() != "FORMAT":
        say("Cancelled. Nothing changed.")
        return
    result = subprocess.run(["/usr/sbin/mkfs.vfat", "-F", "32", "-n", "ANOSESP",
                             chosen["path"]], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    say((result.stdout or "").strip()[-800:])
    if result.returncode:
        say("mkfs.vfat failed; nothing else changed.")
        return
    disk = _disk_parent(chosen)
    suffix = re.search(r"(\d+)$", chosen.get("name", ""))
    if not disk or not suffix:
        say("Cannot determine parent disk / partition number.")
        return
    diskpath = disk.get("path") or ("/dev/" + disk.get("name", ""))
    p = subprocess.run(["/usr/sbin/parted", "-s", diskpath, "set",
                        suffix.group(1), "esp", "on"], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    say((p.stdout or "").strip()[-500:])
    if p.returncode:
        say("FAT32 is written but the ESP GPT flag could not be set.")
    subprocess.run(["/usr/sbin/partprobe", diskpath], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    subprocess.run(["udevadm", "settle", "--timeout=20"], timeout=25,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    say("Dedicated ANOS ESP ready: %s (label ANOSESP)." % chosen["path"])
    say("Now select your ANOS data partition (the new ~12 GiB one) in the list.")


def choose_target(items):
    say("Available partitions (other partitions are not touched):")
    for i, item in enumerate(items, 1):
        say("  %d) %s  %s  %s  %s  [%s]" % (i, item["path"], gib(item["size"]),
                                          item["fstype"] or "no filesystem",
                                          item["label"] or "-", item["model"]))
    if not items:
        say("No usable partition found.")
    while True:
        answer = ask("Select partition number (F = use free space, D = disk tools, E = prepare ANOS ESP)",
                     "1" if items else "D")
        if answer.strip().upper() in ("D", "TOOLS", "DISKTOOLS"):
            return None
        if answer.strip().upper() in ("E", "ESP"):
            prepare_anos_esp(items)
            continue
        if answer.strip().upper() in ("F", "FREE", "FREESPACE", "FREE SPACE"):
            region = choose_free_space()
            if region is not None:
                return dict(region, kind="free-space")
            continue
        try:
            return menu_item(items, answer)
        except (ValueError, IndexError):
            say("Invalid selection.")


def all_disks():
    """Whole disks that are not the live installer medium, with mount state."""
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
        if disk.get("type") != "disk":
            continue
        if (disk.get("name") or "").startswith(("zram", "loop", "ram")):
            continue
        descendants = list(_walk_blockdevices([disk]))
        if any((dev.get("name") or "") in live for dev, _ in descendants):
            continue
        mounted = any(part.get("mountpoints") and any(part["mountpoints"])
                      for part, _ in descendants)
        result.append({
            "path": disk.get("path") or ("/dev/" + disk.get("name", "")),
            "name": disk.get("name", ""), "size": disk.get("size", 0),
            "model": disk.get("model") or "", "mounted": mounted,
            "children": descendants,
        })
    return result


def choose_quick_disk():
    items = all_disks()
    say("Quick install — choose a whole disk. ALL partitions and data on it will be erased.")
    for i, item in enumerate(items, 1):
        say("  %d) %s  %s  %s%s" % (i, item["path"], gib(item["size"]),
                                    item["model"] or "-",
                                    "  [mounted]" if item["mounted"] else ""))
    if not items:
        say("No usable disk found.")
        return None
    while True:
        answer = ask("Select disk number (empty = back)", "")
        if not answer:
            return None
        try:
            return menu_item(items, answer)
        except (ValueError, IndexError):
            say("Invalid selection.")


def quick_install():
    """Erase one whole disk, create GPT ESP + carrier, then reuse install()."""
    chosen = choose_quick_disk()
    if not chosen:
        return 1
    if chosen["mounted"]:
        say("This disk has mounted partitions. Unmount them and retry.")
        return 1
    if int(chosen.get("size") or 0) < MIN_INSTALL_BYTES + 1024 ** 3:
        say("Disk is too small for ANOS (need at least 11 GiB).")
        return 1
    say()
    say("WARNING: the ENTIRE disk %s (%s) will be erased: all partitions and data."
        % (chosen["path"], gib(chosen["size"])))
    if ask("Type ERASE to continue").upper() != "ERASE":
        say("Cancelled. Nothing changed.")
        return 1
    pin = read_pin()
    key = read_key()
    diskpath = chosen["path"]
    say("Creating GPT, ANOS ESP (512 MiB) and ANOS carrier ...")
    wipefs = shutil.which("wipefs")
    if wipefs:
        subprocess.run([wipefs, "-a", diskpath], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run("/usr/sbin/parted", "-s", diskpath, "mklabel", "gpt",
        "mkpart", "ANOS_ESP", "fat32", "1MiB", "513MiB", "set", "1", "esp", "on",
        "mkpart", "ANOS", "ext4", "513MiB", "100%")
    subprocess.run(["/usr/sbin/partprobe", diskpath], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    subprocess.run(["udevadm", "settle", "--timeout=20"], timeout=25,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    data = lsblk()
    disk = next((d for d in data.get("blockdevices", []) if d.get("path") == diskpath), None)
    if not disk:
        say("Disk disappeared after partitioning.")
        return 1
    parts = sorted([d for d, _ in _walk_blockdevices([disk]) if d.get("type") == "part"],
                   key=lambda d: d.get("name", ""))
    if len(parts) < 2:
        say("Partitioning failed.")
        return 1
    esp, carrier = parts[0], parts[1]
    run("/usr/sbin/mkfs.vfat", "-F", "32", "-n", "ANOSESP", esp["path"])
    target = dict(carrier)
    target["model"] = chosen.get("model") or ""
    target.setdefault("fstype", "ext4")
    say("Quick install target: %s; ESP: %s" % (target["path"], esp["path"]))
    return install(target, pin, key)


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
    (esp / "loader/loader.conf").write_text("default anos\ntimeout 5\nauto-entries yes\n", encoding="utf-8")
    (esp / "loader/entries/anos.conf").write_text(
        "title ANOS\nlinux /ANOS/vmlinuz\ninitrd /ANOS/initrd.img\noptions %s\n" % options,
        encoding="utf-8")
    return "EFI/ANOS/BOOTX64.EFI"



def copy_windows_boot_manager(esp_dir, parent, esp_path, work):
    """Copy Windows Boot Manager + BCD from the old ESP for the boot menu."""
    if not parent:
        return False
    for child in parent.get("children", []) or []:
        path = child.get("path") or child.get("name")
        if path == esp_path or (child.get("fstype") or "") not in ("vfat", "fat", "fat32"):
            continue
        point = Path(work) / "windows-esp"
        if point.exists():
            continue
        point.mkdir()
        result = subprocess.run(["mount", "-o", "ro", path, str(point)],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            if result.returncode == 0:
                source = point / "EFI/Microsoft"
                if (source / "Boot/bootmgfw.efi").is_file():
                    destination = esp_dir / "EFI/Microsoft"
                    shutil.copytree(source, destination, dirs_exist_ok=True)
                    say("Windows Boot Manager files copied for the boot menu.")
                    return True
        finally:
            if result.returncode == 0:
                subprocess.run(["umount", str(point)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
            try:
                point.rmdir()
            except OSError:
                pass
    say("Windows Boot Manager not found on another ESP; the menu has ANOS only.")
    return False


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
        names = re.findall(r"^Boot([0-9A-Fa-f]{4})\*?\s+ANOS(?:\s|$)", show, re.M)
        if len(names) > 1:
            keep = names[-1]
            for number in names:
                if number != keep:
                    subprocess.run([tool, "-b", number, "-B"], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
            say("Removed %d duplicate ANOS boot entries." % (len(names) - 1))
            show = subprocess.run([tool], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, check=False).stdout or ""
        number = re.search(r"^Boot([0-9A-Fa-f]{4})\*?\s+ANOS(?:\s|$)", show, re.M)
        order = re.search(r"^BootOrder:\s*([0-9A-Fa-f,]+)", show, re.M)
        if number and order:
            old = [x for x in order.group(1).split(",") if x and x.lower() != number.group(1).lower()]
            wanted = ",".join([number.group(1)] + old)
            changed = subprocess.run([tool, "-o", wanted], stdout=subprocess.PIPE,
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
            parent = _disk_parent(target)
            children = (parent or {}).get("children", [])
            vfat = [c for c in children
                    if (c.get("fstype") or "") in ("vfat", "fat", "fat32")]
            preferred = [c for c in vfat
                         if (c.get("label") or "").upper() == "ANOSESP"]
            esp = (preferred or vfat or [None])[0]
            esp_path = (esp.get("path") or esp.get("name")) if esp else None
            if not esp_path:
                say("No EFI System Partition found. Install the bootloader manually.")
            else:
                esp_dir = Path(work) / "esp"
                esp_dir.mkdir()
                run("mount", esp_path, str(esp_dir))
                try:
                    entry = write_loader(esp_dir, carrier_uuid, generation, root_sha)
                    say("UEFI boot entry files: %s" % entry)
                    copy_windows_boot_manager(esp_dir, parent, esp_path, work)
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
    assemble_raids()
    while True:
        mode = ask("Install mode: 1 = Quick install (whole disk, erases it), 2 = Advanced (select partition)")
        if mode in ("1", "2"):
            break
        say("Choose 1 or 2.")
    if mode.strip() == "1":
        return quick_install()
    diagnosed = False
    while True:
        items = targets()
        if not items and not diagnosed:
            storage_diagnostics()
            diagnosed = True
        selected = choose_target(items)
        if selected is None:
            disk_tools(items)
            continue
        break
    if selected.get("kind") == "free-space":
        if not confirm_free_space(selected):
            say("Cancelled. Nothing changed.")
            return 1
        selected = create_free_space(selected)
        if selected is None:
            return 1
    elif not confirm(selected):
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
