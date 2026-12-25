#!/usr/bin/env python3
"""Create a firmware manifest, verify a signed bundle, or stage it locally."""

import argparse
import ctypes
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
from contextlib import contextmanager


FILES = ("vmlinuz", "initrd.img", "root.ext4")
LIMITS = (128 << 20, 512 << 20, 8 << 30)
MANIFEST = "manifest.json"
SIGNATURE = "manifest.sig"
SLOT_DIRECTORY = "/ANOS/slots"
VAULT_ACTIVE = Path("/run/anos-vault/carrier-open")
DELTA_BLOCK_SIZE = 128 * 1024


def regular_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError(f"{path.name}: expected a regular file")
    return os.fdopen(fd, "rb")


def read_small(path, limit):
    with regular_file(path) as source:
        data = source.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError(f"{path.name}: invalid size")
    return data


def metadata(path, limit, destination=None):
    digest = hashlib.sha256()
    size = 0
    with regular_file(path) as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            size += len(chunk)
            if size > limit:
                raise ValueError(f"{path.name}: size limit exceeded")
            digest.update(chunk)
            if destination is not None:
                destination.write(chunk)
    if size == 0:
        raise ValueError(f"{path.name}: empty file")
    return {"size": size, "sha256": digest.hexdigest()}


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def parse_manifest(raw):
    value = json.loads(raw)
    if (not isinstance(value, dict) or set(value) != {"format", "version", "files"}
            or type(value["format"]) is not int or value["format"] != 1
            or type(value["version"]) is not int or not 1 <= value["version"] < 2**31
            or not isinstance(value["files"], dict) or set(value["files"]) != set(FILES)
            or raw != encode(value)):
        raise ValueError("Invalid firmware manifest")
    for name, limit in zip(FILES, LIMITS):
        entry = value["files"][name]
        if (not isinstance(entry, dict) or set(entry) != {"size", "sha256"}
                or type(entry["size"]) is not int or not 1 <= entry["size"] <= limit
                or not isinstance(entry["sha256"], str)
                or not re.fullmatch(r"[a-f0-9]{64}", entry["sha256"])):
            raise ValueError(f"{name}: invalid manifest entry")
    return value


def authenticate(package, public_key):
    raw = read_small(package / MANIFEST, 8192)
    signature = read_small(package / SIGNATURE, 64)
    if len(signature) != 64:
        raise ValueError("Expected a raw Ed25519 signature")
    # OpenSSL verifies the same bytes we parse and later publish.
    with tempfile.TemporaryDirectory() as work:
        message = Path(work) / MANIFEST
        sig = Path(work) / SIGNATURE
        message.write_bytes(raw)
        sig.write_bytes(signature)
        result = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
             "-rawin", "-in", str(message), "-sigfile", str(sig)],
            capture_output=True,
        )
    if result.returncode:
        raise ValueError("Firmware signature verification failed")
    return raw, signature, parse_manifest(raw)


def verify_payload(source, manifest, target=None):
    for name in FILES:
        expected = manifest["files"][name]
        if target is None:
            actual = metadata(source / name, expected["size"])
        else:
            with (target / name).open("xb") as destination:
                actual = metadata(source / name, expected["size"], destination)
                destination.flush()
                os.fchmod(destination.fileno(), 0o444)
                os.fsync(destination.fileno())
        if actual != expected:
            raise ValueError(f"{name}: payload does not match signed manifest")


def assemble_root_delta(original, delta, destination, size):
    """Write a complete image from a verified base and ordered replacement blocks."""
    header = struct.Struct(">QI")
    with regular_file(original) as base, regular_file(delta) as compressed, \
            gzip.GzipFile(fileobj=compressed) as patch, destination.open("xb") as output:
        if os.fstat(base.fileno()).st_size != size:
            raise ValueError("A root delta requires equal image sizes")
        offset = 0
        while raw := patch.read(header.size):
            if len(raw) != header.size:
                raise ValueError("Truncated root delta header")
            position, length = header.unpack(raw)
            if (position < offset or position >= size or position % DELTA_BLOCK_SIZE
                    or length != min(DELTA_BLOCK_SIZE, size - position)):
                raise ValueError("Invalid root delta block")
            replacement = patch.read(length)
            if len(replacement) != length:
                raise ValueError("Truncated root delta block")
            copy_image_bytes(base, output, position - offset)
            output.write(replacement)
            offset = position + length
            base.seek(offset)
        copy_image_bytes(base, output, size - offset)
        output.flush()
        os.fchmod(output.fileno(), 0o444)
        os.fsync(output.fileno())


def copy_image_bytes(source, destination, remaining):
    while remaining:
        chunk = source.read(min(remaining, 1024 * 1024))
        if not chunk:
            raise ValueError("Root delta base is truncated")
        destination.write(chunk)
        remaining -= len(chunk)


def copy_bundle_payload(package, manifest, scratch, delta_base):
    if delta_base is None:
        verify_payload(package, manifest, scratch)
        return
    for name in FILES:
        expected = manifest["files"][name]
        if name == "root.ext4":
            assemble_root_delta(delta_base, package / "root.delta.gz",
                                scratch / name, expected["size"])
            continue
        with (scratch / name).open("xb") as output:
            actual = metadata(package / name, expected["size"], output)
            output.flush()
            os.fchmod(output.fileno(), 0o444)
            os.fsync(output.fileno())
        if actual != expected:
            raise ValueError(f"{name}: payload does not match signed manifest")


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def clean_incomplete_staging(store):
    removed = False
    for path in store.iterdir():
        if not path.name.startswith(".staging-"):
            continue
        if path.is_symlink() or not path.is_dir():
            path.unlink()
        else:
            shutil.rmtree(path)
        removed = True
    if removed:
        sync_directory(store)


def exchange_directories(first, second):
    # Linux renameat2 with RENAME_EXCHANGE keeps the old directory in place
    # until the verified replacement is ready, including for the same release.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    at_fdcwd, exchange = -100, 2
    if rename(at_fdcwd, os.fsencode(first), at_fdcwd, os.fsencode(second), exchange):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(second))


def stage(package, public_key, store, newer_than=0, *, repair=False, delta_base=None):
    raw, signature, manifest = authenticate(package, public_key)
    if manifest["version"] <= newer_than:
        raise ValueError("Candidate version must be newer than the active version")
    store = store.resolve(strict=True)
    destination = store / hashlib.sha256(raw).hexdigest()
    with (store / ".stage.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        clean_incomplete_staging(store)
        if destination.is_symlink():
            raise ValueError("Staging destination must not be a symlink")
        exists = destination.exists()
        if exists:
            if not destination.is_dir() or destination.is_mount():
                raise ValueError("Staging destination must be a directory on the carrier")
            try:
                if (read_small(destination / MANIFEST, 8192) != raw
                        or read_small(destination / SIGNATURE, 64) != signature):
                    raise ValueError("Staging destination already contains different metadata")
                verify_payload(destination, manifest)
            except (OSError, ValueError):
                if not repair:
                    raise
            else:
                return destination
        with tempfile.TemporaryDirectory(prefix=".staging-", dir=store) as work:
            scratch = Path(work)
            copy_bundle_payload(package, manifest, scratch, delta_base)
            for name, data in ((MANIFEST, raw), (SIGNATURE, signature)):
                with (scratch / name).open("xb") as output:
                    output.write(data)
                    output.flush()
                    os.fchmod(output.fileno(), 0o444)
                    os.fsync(output.fileno())
            verify_payload(scratch, manifest)
            sync_directory(scratch)
            if exists:
                exchange_directories(scratch, destination)
            else:
                scratch.rename(destination)
            sync_directory(store)
    return destination


def slot_path(carrier):
    base = carrier.resolve(strict=True) / "ANOS" / "slots"
    if base.resolve(strict=True) != base or not base.is_dir():
        raise ValueError("Expected an ANOS slot store without symlink components")
    return base


@contextmanager
def slot_store(carrier):
    base = slot_path(carrier)
    with (base / ".slots.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield base


def slot_metadata(base, generation, public_key):
    if not re.fullmatch(r"[a-f0-9]{64}", generation):
        raise ValueError("Invalid slot generation")
    path = base / generation
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Slot generation is missing")
    raw, _, manifest = authenticate(path, public_key)
    if hashlib.sha256(raw).hexdigest() != generation:
        raise ValueError("Slot generation does not match manifest")
    verify_payload(path, manifest)
    return manifest


def boot_config(active, candidate=None, active_root=None, candidate_root=None):
    def launch(generation, root_hash, indent):
        directory = f"{SLOT_DIRECTORY}/{generation}"
        boot_parameters = f"anos.generation={generation}"
        if root_hash:
            boot_parameters += f" anos.firmware=1 anos.carrier=$anos_carrier anos.root_sha256={root_hash}"
        return [
            f'{indent}echo "ANOS boot {generation}"',
            f"{indent}if linux {directory}/vmlinuz ro systemd.volatile=state "
            f"root=/dev/mapper/anos-root {boot_parameters} console=tty0 console=ttyS0,115200; then",
            f"{indent}    if initrd {directory}/initrd.img; then",
            f"{indent}        boot",
            f"{indent}    fi",
            f"{indent}fi",
        ]

    lines = ["# Generated by firmware-package.py", f"# active={active}"]
    if candidate:
        lines.append(f"# candidate={candidate}")
    if active_root:
        lines.append(f"# active_root={active_root}")
    if candidate_root:
        lines.append(f"# candidate_root={candidate_root}")
    if active_root or candidate_root:
        lines.append("probe --fs-uuid --set=anos_carrier ($root)")
    if candidate:
        env = f"{SLOT_DIRECTORY}/{candidate}/trial.env"
        lines += [
            "set anos_trial=",
            f"load_env --file {env} anos_trial",
            'if [ "$anos_trial" = ready ]; then',
            "    set anos_trial=used",
            f"    if save_env --file {env} anos_trial; then",
            *launch(candidate, candidate_root, "        "),
            "    fi",
            "fi",
        ]
    return ("\n".join(lines + launch(active, active_root, "") + [""])).encode()


def read_boot_config(base):
    raw = read_small(base / "boot.cfg", 8192)
    marker = re.match(rb"# Generated by firmware-package.py\n# active=([a-f0-9]{64})\n"
                      rb"(?:# candidate=([a-f0-9]{64})\n)?"
                      rb"(?:# active_root=([a-f0-9]{64})\n)?"
                      rb"(?:# candidate_root=([a-f0-9]{64})\n)?", raw)
    if not marker:
        raise ValueError("Invalid boot configuration")
    state = tuple(value.decode() if value else None for value in marker.groups())
    if raw != boot_config(*state):
        raise ValueError("Boot configuration does not match slot state")
    return state


def publish_config(base, active, candidate=None, active_root=None, candidate_root=None):
    with tempfile.TemporaryDirectory(prefix=".boot-", dir=base) as work:
        temporary = Path(work) / "boot.cfg"
        with temporary.open("xb") as output:
            output.write(boot_config(active, candidate, active_root, candidate_root))
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(base / "boot.cfg")
        sync_directory(base)
    systemd_boot_sync(active, candidate, active_root, candidate_root, base)



def _remove_slot(base, generation):
    if not generation or not re.fullmatch(r"[a-f0-9]{64}", generation):
        return
    path = base / generation
    if path.is_symlink() or not path.is_dir():
        return
    shutil.rmtree(path)
    sync_directory(base)


SYSTEMD_BOOT_ESP = Path("/boot/efi")


def _cmdline_value(name):
    try:
        parts = Path("/proc/cmdline").read_text().split()
    except OSError:
        return None
    prefix = name + "="
    for part in parts:
        if part.startswith(prefix):
            return part[len(prefix):]
    return None


def _bootctl(esp, *args):
    result = subprocess.run(
        ["bootctl", "--esp-path", str(esp), *args],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
    )
    if result.returncode:
        raise ValueError("bootctl %s failed: %s" % (
            " ".join(args), (result.stdout or "unknown error").strip()[-500:]))


def _vfat_partitions():
    try:
        raw = subprocess.check_output(
            ["lsblk", "-J", "-b", "-o", "NAME,PATH,FSTYPE"], text=True)
        data = json.loads(raw)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return []
    found = []
    seen = set()

    def walk(children):
        for part in children or []:
            path = part.get("path") or ("/dev/" + part.get("name", ""))
            kind = (part.get("fstype") or "").lower()
            if not kind:
                try:
                    kind = subprocess.check_output(
                        ["blkid", "-o", "value", "-s", "TYPE", path],
                        stderr=subprocess.DEVNULL, text=True).strip().lower()
                except (OSError, subprocess.CalledProcessError):
                    kind = ""
            if kind in ("vfat", "fat", "fat32") and path not in seen:
                seen.add(path)
                found.append(path)
            walk(part.get("children") or [])

    for disk in data.get("blockdevices", []) or []:
        walk(disk.get("children") or [])
    return found


def _find_esp():
    """Find the ESP holding loader/entries/anos.conf (mount it if needed)."""
    if (SYSTEMD_BOOT_ESP / "loader/entries/anos.conf").is_file():
        return SYSTEMD_BOOT_ESP, False
    for device in _vfat_partitions():
        place = Path(tempfile.mkdtemp(
            prefix="anos-esp-", dir="/run" if os.access("/run", os.W_OK) else None))
        if subprocess.run(["mount", device, str(place)],
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode:
            place.rmdir()
            continue
        if (place / "loader/entries/anos.conf").is_file():
            return place, True
        subprocess.run(["umount", str(place)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        place.rmdir()
    return None, False


def systemd_boot_sync(active, candidate=None, active_root=None, candidate_root=None, slots=None):
    """Keep systemd-boot entries in step with the signed A/B slot state."""
    esp, temporary = _find_esp()
    if esp is None:
        return
    try:
        entries = esp / "loader" / "entries"
        carrier = _cmdline_value("anos.carrier")
        if not carrier or not active_root:
            return

        # ESP is small (512 MiB). Earlier versions kept every generation's
        # kernel+initrd here forever (~50 MiB each), so a long-lived device
        # eventually failed to arm a new candidate. Keep only the active
        # generation and the candidate being staged; always restage the
        # candidate so a partial copy from an interrupted arm cannot persist.
        generations = esp / "ANOS"
        keep = {active}
        if candidate:
            keep.add(candidate)
        if generations.is_dir():
            for child in generations.iterdir():
                if (child.is_dir() and re.fullmatch(r"[a-f0-9]{64}", child.name)
                        and child.name not in keep):
                    shutil.rmtree(child)
        if candidate and candidate != active:
            candidate_dir = generations / candidate
            if candidate_dir.exists():
                shutil.rmtree(candidate_dir)

        def stage_boot_files(generation):
            """Copy per-generation kernel/initrd to the ESP.

            The shared /ANOS/initrd.img has a verity descriptor for one root
            only; a candidate must not boot it with a different root hash.
            """
            if slots is None:
                return
            source = Path(slots) / generation
            target = esp / "ANOS" / generation
            target.mkdir(parents=True, exist_ok=True)
            for name in ("vmlinuz", "initrd.img"):
                temporary = target / (name + ".tmp")
                shutil.copyfile(source / name, temporary)
                os.chmod(temporary, 0o644)
                os.replace(temporary, target / name)

        def write_entry(name, generation, root_hash, title):
            options = (
                "ro systemd.volatile=state root=/dev/mapper/anos-root "
                "anos.generation=%s anos.firmware=1 anos.carrier=%s "
                "anos.root_sha256=%s console=tty0 console=ttyS0,115200"
                % (generation, carrier, root_hash)
            )
            (entries / name).write_text(
                "title %s\nlinux /ANOS/%s/vmlinuz\ninitrd /ANOS/%s/initrd.img\noptions %s\n"
                % (title, generation, generation, options), encoding="utf-8")

        stage_boot_files(active)

        write_entry("anos.conf", active, active_root, "ANOS")
        candidate_entry = entries / "anos-candidate.conf"
        if candidate and candidate_root:
            stage_boot_files(candidate)
            write_entry("anos-candidate.conf", candidate, candidate_root, "ANOS candidate")
            _bootctl(esp, "set-oneshot", "anos-candidate.conf")
        else:
            try:
                candidate_entry.unlink()
            except FileNotFoundError:
                pass
            _bootctl(esp, "set-oneshot", "")
        os.sync()
    finally:
        if temporary:
            subprocess.run(["umount", str(esp)], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)


def prepare_trial(path):
    if shutil.which("grub-editenv") is None:
        # systemd-boot installations use LoaderEntryOneShot, not GRUB trial.env.
        return
    with tempfile.TemporaryDirectory(prefix=".env-", dir=path.parent) as work:
        temporary = Path(work) / "trial.env"
        for args in (["create"], ["set", "anos_trial=ready"]):
            subprocess.run(["grub-editenv", str(temporary), *args], check=True)
        with temporary.open("rb") as file:
            os.fsync(file.fileno())
        temporary.replace(path)
        sync_directory(path.parent)


def root_digest(package, public_key):
    _, _, manifest = authenticate(package, public_key)
    return manifest["files"]["root.ext4"]["sha256"]


def running_generation():
    args = Path("/proc/cmdline").read_text().split()
    generations = [arg.split("=", 1)[1] for arg in args if arg.startswith("anos.generation=")]
    return generations[0] if len(generations) == 1 else None


def update_slots(args):
    with slot_store(args.carrier) as base:
        if args.command == "recover":
            restored = stage(args.package, args.public_key, base, repair=True)
            publish_config(base, restored.name, active_root=root_digest(restored, args.public_key))
            return restored.name
        if args.command == "initialize":
            if os.path.lexists(base / "boot.cfg"):
                raise ValueError("Slots already initialized")
            active = stage(args.package, args.public_key, base).name
            publish_config(base, active, active_root=root_digest(base / active, args.public_key))
            return active
        active, candidate, active_root, candidate_root = read_boot_config(base)
        if args.command in ("arm", "arm-delta"):
            if candidate:
                raise ValueError("Resolve the current trial before arming another")
            current = slot_metadata(base, active, args.public_key)
            delta_base = base / active / "root.ext4" if args.command == "arm-delta" else None
            candidate = stage(args.package, args.public_key, base,
                              newer_than=current["version"], delta_base=delta_base).name
            prepare_trial(base / candidate / "trial.env")
            publish_config(base, active, candidate, active_root,
                           root_digest(base / candidate, args.public_key))
            return candidate
        if not candidate:
            raise ValueError("There is no pending trial")
        if args.command == "confirm":
            if running_generation() != candidate:
                raise ValueError("The candidate generation is not running")
            manifest = slot_metadata(base, candidate, args.public_key)
            if candidate_root != manifest["files"]["root.ext4"]["sha256"]:
                raise ValueError("Boot configuration does not match the candidate root image")
            previous = active
            active = candidate
            active_root = candidate_root
        else:
            previous = None
        publish_config(base, active, active_root=active_root)
        if args.command == "confirm" and previous != active:
            _remove_slot(base, previous)
        elif args.command == "cancel":
            _remove_slot(base, candidate)
        return active


def inspect_slots(carrier, public_key):
    base = slot_path(carrier)
    active, candidate, active_root, candidate_root = read_boot_config(base)
    failures = []
    for role, generation, root_hash in (
        ("Active", active, active_root), ("Candidate", candidate, candidate_root)
    ):
        if not generation:
            continue
        try:
            manifest = slot_metadata(base, generation, public_key)
            if root_hash != manifest["files"]["root.ext4"]["sha256"]:
                raise ValueError("Boot configuration does not match the signed root image")
        except (OSError, ValueError) as error:
            failures.append(role)
            print(f"{role} {generation}: {error}", flush=True)
        else:
            print(f"{role} {generation}: verified version {manifest['version']}", flush=True)
    if failures:
        raise ValueError("Slot verification failed: " + ", ".join(failures))


def confirm_ready(public_key):
    carrier = Path("/run/anos-firmware")
    if not carrier.is_mount() or carrier.is_symlink():
        raise ValueError("Slot carrier is not mounted")
    if os.stat("/").st_dev != os.stat("/dev/mapper/anos-root").st_rdev:
        raise ValueError("The verified slot is not the running root")
    _, candidate, _, _ = read_boot_config(carrier / "ANOS" / "slots")
    if not candidate or running_generation() != candidate:
        return
    ready = json.loads(read_small(Path("/run/anos-kiosk/ui-ready.json"), 8192))
    uptime = float(Path("/proc/uptime").read_text().split()[0])
    if (not isinstance(ready, dict) or ready.get("version") != 1
            or type(ready.get("automatic")) is not bool
            or type(ready.get("mainStartBootSeconds")) not in (int, float)
            or type(ready.get("uiReadyBootSeconds")) not in (int, float)
            or not 0 < ready["mainStartBootSeconds"] <= ready["uiReadyBootSeconds"] <= uptime + 1):
        raise ValueError("AI Shell UI readiness report is invalid")
    with open("/run/anos-firmware-mount.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        vault_active = carrier_vault_active()
        subprocess.run(["mount", "-o", "remount,rw,nosuid,nodev,noexec", carrier], check=True)
        try:
            confirmed = update_slots(argparse.Namespace(command="confirm", carrier=carrier, public_key=public_key))
            print(f"Confirmed ANOS firmware {confirmed}", flush=True)
        finally:
            if not vault_active:
                subprocess.run(["mount", "-o", "remount,ro,nosuid,nodev,noexec", carrier], check=True)


def carrier_vault_active():
    try:
        info = VAULT_ACTIVE.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o077):
        raise ValueError("Session vault state marker is invalid")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("manifest", "verify", "stage"):
        command = commands.add_parser(name)
        command.add_argument("package", type=Path)
        if name == "manifest":
            command.add_argument("version", type=int)
        else:
            command.add_argument("public_key", type=Path)
        if name == "stage":
            command.add_argument("store", type=Path)
    for name in ("initialize", "arm", "arm-delta", "confirm", "cancel", "inspect", "recover"):
        command = commands.add_parser(name)
        command.add_argument("carrier", type=Path)
        if name in ("initialize", "arm", "arm-delta", "recover"):
            command.add_argument("package", type=Path)
        if name != "cancel":
            command.add_argument("public_key", type=Path)
    commands.add_parser("confirm-ready").add_argument("public_key", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "manifest":
            raw = encode({"format": 1, "version": args.version, "files": {
                name: metadata(args.package / name, limit) for name, limit in zip(FILES, LIMITS)
            }})
            parse_manifest(raw)
            print(raw.decode(), end="")
        elif args.command == "verify":
            _, _, manifest = authenticate(args.package, args.public_key)
            verify_payload(args.package, manifest)
            print(f"Verified firmware version {manifest['version']}")
        elif args.command == "stage":
            print(stage(args.package, args.public_key, args.store))
        elif args.command == "confirm-ready":
            confirm_ready(args.public_key)
        elif args.command == "inspect":
            inspect_slots(args.carrier, args.public_key)
        else:
            print(update_slots(args))
    except (OSError, EOFError, ValueError, RecursionError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Firmware package: {error}\n")


if __name__ == "__main__":
    main()
