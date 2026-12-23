#!/usr/bin/env python3
"""Root broker for the ANOS session vault."""

import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import stat
import struct
import subprocess
import sys
import time

BASE = Path("/run/anos-vault")
DEDICATED_STORE = BASE / "store"
CARRIER = Path("/run/anos-firmware")
LANGUAGE = CARRIER / "ANOS/language.json"
GUARD_LATEST = CARRIER / "ANOS/customizations/latest.json"
GUARD_POLICY = CARRIER / "ANOS/state-guard-policy.json"
LOCALE_DIR = Path("/opt/anos/apps/ai-shell/locales")
CARRIER_LOCK = Path("/run/anos-firmware-mount.lock")
MOUNT = BASE / "session"
DATA = MOUNT / "data"
ACTIVE = BASE / "carrier-open"
MAPPER = "anos-session-vault"
DEVICE = Path("/dev/mapper") / MAPPER
SIZE = 2 * 1024**3
STORE = DEDICATED_STORE
VAULT = STORE / "vault.luks"
PENDING = STORE / ".enrolling"
ATTEMPTS = STORE / "attempts.json"
BACKEND = None
carrier_lock = None

BOOT_UNITS = (
    "anos-slot-root.service", "systemd-udev-trigger.service", "NetworkManager.service",
    "anos-acer-slot-profile.service", "anos-vault.service", "anos-kiosk.service",
    "anos-slot-confirm.service",
)
BOOT_EVENTS = {
    "7d4958e842da4a758f6c1cdc7b36dcc5": "starting",
    "39f53479d3a045ac8e11786248231fbf": "started",
    "be02cf6855d2428ba40df7e9d022f03d": "start-failed",
    "d9b373ed55a64feb8242e02dbe79a49c": "failed",
    "5eb03494b6584870a536b337290809b3": "restart",
    "9d1aaa27d60140bd96365438aad20286": "stopped",
}


def run(*args, pin=None, check=True):
    return subprocess.run(
        args, input=pin, stdin=subprocess.DEVNULL if pin is None else None,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=check, timeout=90,
    )


def mounted(path):
    return run("mountpoint", "-q", str(path), check=False).returncode == 0


def cmdline_values(name):
    pattern = rf"(?:^|\s){re.escape(name)}=([^\s]+)(?=\s|$)"
    return re.findall(pattern, Path("/proc/cmdline").read_text())


def set_store(path, backend):
    global STORE, VAULT, PENDING, ATTEMPTS, BACKEND
    STORE = path
    VAULT = STORE / "vault.luks"
    PENDING = STORE / ".enrolling"
    ATTEMPTS = STORE / "attempts.json"
    BACKEND = backend


def verify_mount(source, point):
    if not stat.S_ISBLK(source.stat().st_mode) or not mounted(point):
        raise RuntimeError("unexpected vault backing mount")
    actual = run("findmnt", "-nro", "MAJ:MIN", "--mountpoint", str(point)).stdout.strip()
    device = source.stat().st_rdev
    if actual != f"{os.major(device)}:{os.minor(device)}".encode():
        raise RuntimeError("unexpected vault backing mount")


def secure_directory(path, private=False, create=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            return False
        path.mkdir(mode=0o700 if private else 0o755)
        info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0:
        raise RuntimeError("vault backing directory must be root owned")
    if private and info.st_mode & 0o077:
        raise RuntimeError("vault backing directory permissions are too broad")
    if not private and info.st_mode & 0o022:
        raise RuntimeError("vault backing directory permissions are unsafe")
    return True


def secure_file(path, expected_size=None):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise RuntimeError("vault backing file permissions are unsafe")
    if expected_size is not None and info.st_size != expected_size:
        raise RuntimeError("vault file has an unexpected size")
    return True


def storage():
    carriers = cmdline_values("anos.carrier")
    if carriers:
        if len(carriers) != 1 or not re.fullmatch(r"[0-9a-fA-F-]{36}", carriers[0]):
            raise RuntimeError("carrier filesystem not configured")
        identifier = carriers[0].lower()
        source = (Path("/dev/disk/by-uuid") / identifier).resolve(strict=True)
        filesystem = run("blkid", "-p", "-s", "TYPE", "-o", "value", str(source)).stdout.strip()
        if filesystem != b"ext4":
            raise RuntimeError("carrier filesystem must be ext4")
        CARRIER.mkdir(mode=0o700, parents=True, exist_ok=True)
        if CARRIER.is_symlink():
            raise RuntimeError("invalid carrier mount point")
        if not mounted(CARRIER):
            run("mount", "-t", "ext4", "-o", "ro,nosuid,nodev,noexec", str(source), str(CARRIER))
        verify_mount(source, CARRIER)
        if CARRIER.is_symlink():
            raise RuntimeError("invalid carrier mount point")
        directory = CARRIER / "ANOS"
        if not secure_directory(directory):
            raise RuntimeError("ANOS slot directory is missing")
        set_store(directory / "session-vault", "carrier")
        secure_directory(STORE, private=True)
        secure_file(VAULT, SIZE)
        secure_file(PENDING)
        secure_file(ATTEMPTS)
        return

    partitions = cmdline_values("anos.vault")
    if len(partitions) != 1:
        raise RuntimeError("vault backing storage not configured")
    match = re.fullmatch(r"PARTUUID=([0-9a-fA-F-]{36})", partitions[0])
    if not match:
        raise RuntimeError("vault backing partition not configured")
    source = (Path("/dev/disk/by-partuuid") / match[1].lower()).resolve(strict=True)
    label = run("blkid", "-p", "-s", "LABEL", "-o", "value", str(source)).stdout.strip()
    if not stat.S_ISBLK(source.stat().st_mode) or label != b"ANOS-VAULT-STORE":
        raise RuntimeError("unexpected vault backing partition")
    if not mounted(DEDICATED_STORE):
        run("mount", "-t", "ext4", "-o", "nosuid,nodev,noexec", str(source), str(DEDICATED_STORE))
    verify_mount(source, DEDICATED_STORE)
    if DEDICATED_STORE.stat().st_uid != 0 or DEDICATED_STORE.stat().st_mode & 0o022:
        raise RuntimeError("vault backing filesystem must be root owned")
    set_store(DEDICATED_STORE, "partition")
    secure_file(VAULT, SIZE)
    secure_file(PENDING)
    secure_file(ATTEMPTS)


def acquire_carrier_lock():
    global carrier_lock
    if carrier_lock is None:
        stream = CARRIER_LOCK.open("a")
        fcntl.flock(stream, fcntl.LOCK_EX)
        carrier_lock = stream


def carrier_options():
    return set(run("findmnt", "-nro", "OPTIONS", "--mountpoint", str(CARRIER)).stdout.decode().strip().split(","))


def remount_carrier(mode):
    run("mount", "-o", f"remount,{mode},nosuid,nodev,noexec", str(CARRIER))
    options = carrier_options()
    if mode not in options:
        raise RuntimeError("carrier mount mode could not be changed")


def release_carrier_lock():
    global carrier_lock
    if carrier_lock is not None:
        fcntl.flock(carrier_lock, fcntl.LOCK_UN)
        carrier_lock.close()
        carrier_lock = None


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_json(path, data):
    pending = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(pending, flags, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending, path)
        sync_dir(path.parent)
    except Exception:
        pending.unlink(missing_ok=True)
        raise


def close_session():
    if mounted(MOUNT):
        run("umount", str(MOUNT))
    if DEVICE.exists():
        run("cryptsetup", "close", MAPPER)


def state_detach():
    """Снять overlay state-слоя: иначе /run/anos-firmware нельзя remount в ro."""
    script = "/opt/anos/bin/anos-state.py"
    if os.path.exists(script):
        run("/usr/bin/python3", "-B", script, "detach", check=False)


def state_apply():
    """Применить state-слой сразу после успешной разблокировки Сейфа."""
    script = "/opt/anos/bin/anos-state.py"
    if os.path.exists(script):
        run("/usr/bin/python3", "-B", script, "apply", check=False)
        cloud = "/opt/anos/bin/anos-cloud-config.py"
        if os.path.exists(cloud):
            env = dict(os.environ)
            env["ANOS_CLOUD_TIMEOUT"] = "4"
            try:
                result = subprocess.run(
                    ["/usr/bin/python3", "-B", cloud, "reconcile"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, timeout=20, check=False, env=env,
                )
                if result.stdout.strip():
                    print("anos-vault: cloud-reconcile: " + result.stdout.strip()[-2000:],
                          file=sys.stderr, flush=True)
            except (OSError, subprocess.SubprocessError) as error:
                print("anos-vault: cloud-reconcile: %s" % error, file=sys.stderr, flush=True)
            update = "/opt/anos/bin/anos-update.py"
            if os.path.exists(update):
                try:
                    check = subprocess.run(
                        ["/usr/bin/python3", "-B", update, "check", "--quiet"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, timeout=25, check=False,
                    )
                    if check.stdout.strip():
                        print("anos-vault: update-check: " + check.stdout.strip()[-1000:],
                              file=sys.stderr, flush=True)
                except (OSError, subprocess.SubprocessError) as error:
                    print("anos-vault: update-check: %s" % error, file=sys.stderr, flush=True)
        guard = "/opt/anos/bin/anos-state-guard.py"
        if os.path.exists(guard):
            try:
                result = subprocess.run(
                    ["/usr/bin/python3", "-B", guard], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    timeout=30, check=False,
                )
                if result.stdout.strip():
                    print("anos-vault: state-guard: " + result.stdout.strip()[-2000:],
                          file=sys.stderr, flush=True)
            except (OSError, subprocess.SubprocessError) as error:
                print("anos-vault: state-guard: %s" % error, file=sys.stderr, flush=True)


def lock():
    state_detach()
    if BACKEND == "carrier" or carrier_lock is not None:
        acquire_carrier_lock()
    close_session()
    if BACKEND == "carrier" or carrier_lock is not None:
        ACTIVE.unlink(missing_ok=True)
        if mounted(CARRIER):
            if "rw" in carrier_options():
                os.sync()
                try:
                    remount_carrier("ro")
                except (OSError, subprocess.SubprocessError, RuntimeError) as error:
                    # Без state-слоя ro ставился; после overlay он иногда EBUSY
                    # (writer/remove-count верхнего ext4). Не срываем блокировку
                    # Сейфа: сессия уже закрыта, PIN-гейт должен показаться.
                    print("anos-vault: carrier stays rw: %s" % (error,), file=sys.stderr, flush=True)
        sync_dir(BASE)
        release_carrier_lock()


def disconnect_wifi():
    active = run("nmcli", "-t", "-f", "UUID,NAME", "connection", "show", check=False)
    for line in active.stdout.decode(errors="replace").splitlines():
        match = re.fullmatch(r"([0-9a-f-]{36}):ANOS-([0-9a-f-]{36})", line)
        if match and match[1] == match[2]:
            run("nmcli", "--wait", "5", "connection", "delete", "uuid", match[1], check=False)


def open_mapping(path, pin):
    return run("cryptsetup", "open", "--type", "luks2", "--key-file", "-", str(path),
               MAPPER, pin=pin, check=False).returncode


def mount_session():
    run("mount", "-t", "ext4", "-o", "nosuid,nodev,noexec", str(DEVICE), str(MOUNT))


def writable_store(reserve_vault=False):
    if BACKEND != "carrier":
        return
    acquire_carrier_lock()
    try:
        if "rw" not in carrier_options():
            remount_carrier("rw")
        secure_directory(CARRIER / "ANOS")
        secure_directory(STORE, private=True, create=True)
        if reserve_vault and shutil.disk_usage(CARRIER).free < SIZE + 64 * 1024**2:
            raise RuntimeError("not enough free space for the session vault")
        mark_carrier_active()
    except Exception:
        lock()
        raise


def mark_carrier_active():
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    fd = os.open(ACTIVE, flags, 0o600)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    sync_dir(BASE)


def enroll(pin, uid, gid):
    PENDING.unlink(missing_ok=True)
    try:
        with PENDING.open("xb") as stream:
            os.posix_fallocate(stream.fileno(), 0, SIZE)
        run("cryptsetup", "luksFormat", "--type", "luks2", "--pbkdf", "argon2id",
            "--pbkdf-memory", "262144", "--pbkdf-parallel", "2", "--batch-mode",
            "--key-file", "-", str(PENDING), pin=pin)
        if open_mapping(PENDING, pin):
            raise RuntimeError("new vault could not open")
        run("mkfs.ext4", "-q", str(DEVICE))
        mount_session()
        DATA.mkdir(mode=0o700)
        os.chown(DATA, uid, gid)
        close_session()
        with PENDING.open("rb") as stream:
            os.fsync(stream.fileno())
        PENDING.replace(VAULT)
        sync_dir(STORE)
    finally:
        close_session()
        PENDING.unlink(missing_ok=True)


def state():
    try:
        return json.loads(ATTEMPTS.read_text())
    except FileNotFoundError:
        return {"count": 0, "until": 0}


def boot_log():
    # Read structured system manager events. Never forward a journal message.
    try:
        result = subprocess.run(
            ["/usr/bin/journalctl", "--boot=0", "--no-pager", "--quiet",
             "--lines=20", "--output=json", "--output-fields=_PID,UNIT,MESSAGE_ID",
             "_PID=1", *(f"UNIT={unit}" for unit in BOOT_UNITS),
             *(f"MESSAGE_ID={event}" for event in BOOT_EVENTS)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return {"error": "Журнал загрузки недоступен."}
    events = []
    for line in result.stdout.splitlines():
        try:
            entry = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(entry, dict):
            continue
        unit = entry.get("UNIT")
        kind = entry.get("MESSAGE_ID")
        stamp = entry.get("__MONOTONIC_TIMESTAMP")
        if (entry.get("_PID") != "1" or unit not in BOOT_UNITS or not isinstance(kind, str) or kind not in BOOT_EVENTS
                or not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{1,14}", stamp)):
            continue
        events.append({"unit": unit, "kind": BOOT_EVENTS[kind], "ms": int(stamp) // 1000})
    return {"events": events[-20:]}


def state_guard_status():
    try:
        record = json.loads(GUARD_LATEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = None
    try:
        policy = json.loads(GUARD_POLICY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        policy = {}
    return {"record": record, "preserveCustomizations": policy.get("preserveCustomizations") is True}


def state_guard_set_policy(preserve):
    if type(preserve) is not bool:
        return {"error": "Bad customization setting."}
    atomic_json(GUARD_POLICY, {"preserveCustomizations": preserve})
    return {"preserveCustomizations": preserve}


def state_guard_restore():
    try:
        record = json.loads(GUARD_LATEST.read_text(encoding="utf-8"))
        backup = (CARRIER / record["backup"]).resolve()
        backup.relative_to((CARRIER / "ANOS/customizations").resolve())
    except (OSError, ValueError, KeyError, TypeError):
        return {"error": "Нет сохранённой пользовательской версии."}
    app = Path("/opt/anos/apps/ai-shell")
    restored = []
    try:
        for source in sorted(backup.iterdir()):
            if not source.is_file():
                continue
            target = app / source.name
            tmp = target.with_name(".restore-" + source.name + ".tmp")
            with open(tmp, "wb") as stream:
                stream.write(source.read_bytes())
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, target)
            restored.append(source.name)
        atomic_json(GUARD_POLICY, {"preserveCustomizations": True})
        record["restored"] = int(time.time())
        atomic_json(GUARD_LATEST, record)
    except OSError as error:
        return {"error": str(error)}
    return {"restored": restored, "preserveCustomizations": True}


def read_language():
    try:
        value = json.loads(LANGUAGE.read_text(encoding="utf-8")).get("language")
        if isinstance(value, str) and value in {p.stem for p in LOCALE_DIR.glob("*.json")}:
            return value
    except (OSError, ValueError, AttributeError):
        pass
    return "en"


def write_language(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?", value):
        return None
    if not (LOCALE_DIR / (value + ".json")).is_file():
        return None
    atomic_json(LANGUAGE, {"language": value})
    return value


def handle(request, uid, gid):
    action = request.get("action")
    if action == "lock":
        if uid != 0:
            raise RuntimeError("not authorized")
        lock()
        disconnect_wifi()
        return {"state": "locked"}

    if action == "boot-log":
        return boot_log()
    if action == "language":
        return {"language": read_language()}
    if action == "set-language":
        code = write_language(request.get("language"))
        if code is None:
            return {"error": "Unknown language."}
        return {"language": code}

    storage()
    if action == "status":
        if mounted(MOUNT):
            return {"state": "open", "language": read_language()}
        return {"state": "locked" if secure_file(VAULT, SIZE) else "new", "language": read_language()}
    if action == "state-guard-status":
        return state_guard_status()
    if action == "state-guard-policy":
        return state_guard_set_policy(request.get("preserve"))
    if action == "state-guard-restore":
        return state_guard_restore()
    if action not in ("enroll", "unlock") and action != "reset":
        return {"error": "Unknown operation."}

    writable_store(reserve_vault=action == "enroll" and not VAULT.exists())
    keep_open = False
    try:
        if mounted(MOUNT) or DEVICE.exists():
            raise RuntimeError("vault already open")
        if action == "reset" and request.get("confirmation") in ("DELETE VAULT", "УДАЛИТЬ СЕЙФ") and secure_file(VAULT, SIZE):
            run("cryptsetup", "erase", "--batch-mode", str(VAULT))
            VAULT.unlink()
            ATTEMPTS.unlink(missing_ok=True)
            sync_dir(STORE)
            return {"state": "new"}
        pin = request.get("pin")
        if action not in ("enroll", "unlock") or not isinstance(pin, str) or not re.fullmatch(r"[0-9]{10,32}", pin):
            return {"error": "Enter a PIN with 10 to 32 digits."}
        pin = pin.encode("ascii")
        if action == "enroll" and not VAULT.exists():
            enroll(pin, uid, gid)
        elif action != "unlock" or not secure_file(VAULT, SIZE):
            raise RuntimeError("unexpected vault state")

        previous = state()
        now = time.time()
        delay = min(300, 2 ** min(previous["count"], 9))
        remaining = min(delay, max(0, previous["until"] - now))
        if remaining:
            return {"retry": int(remaining) + 1}
        count = min(previous["count"] + 1, 10)
        atomic_json(ATTEMPTS, {"count": count, "until": now + min(300, 2 ** min(count, 9))})
        result = open_mapping(VAULT, pin)
        if result == 2:
            atomic_json(ATTEMPTS, {"count": count, "until": time.time() + min(300, 2 ** min(count, 9))})
            return {"error": "Incorrect PIN."}
        if result:
            raise RuntimeError("opening the vault failed")
        try:
            mount_session()
            if DATA.stat().st_uid != uid or DATA.stat().st_mode & 0o077:
                raise RuntimeError("invalid session directory")
            atomic_json(ATTEMPTS, {"count": 0, "until": 0})
        except Exception:
            close_session()
            raise
        if BACKEND == "carrier":
            release_carrier_lock()
            state_apply()
        keep_open = True
        return {"state": "open"}
    finally:
        if not keep_open:
            lock()


def request_lock():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.connect("/run/anos-vault-control.sock")
        conn.sendall(b'{"action":"lock"}\n')
        response = json.loads(conn.makefile("rb").readline(512))
    if response.get("error"):
        raise RuntimeError(response["error"])


def main():
    if sys.argv[1:] == ["lock"]:
        request_lock()
        return
    if sys.argv[1:] == ["shutdown"]:
        os.umask(0o077)
        BASE.mkdir(exist_ok=True)
        MOUNT.mkdir(mode=0o755, exist_ok=True)
        storage()
        lock()
        return
    os.umask(0o077)
    BASE.mkdir(exist_ok=True)
    BASE.chmod(0o711)
    MOUNT.mkdir(mode=0o755, exist_ok=True)
    if cmdline_values("anos.carrier"):
        storage()
        lock()
    account = pwd.getpwnam("anos-kiosk")
    # systemd passes the listening socket on descriptor 3.
    with socket.socket(fileno=3) as server:
        while True:
            conn, _ = server.accept()
            with conn:
                conn.settimeout(4)
                uid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
                try:
                    line = conn.makefile("rb").readline(512)
                    if not line.endswith(b"\n"):
                        continue
                    request = json.loads(line)
                    if uid != account.pw_uid and not (uid == 0 and request.get("action") == "lock"):
                        continue
                    with (BASE / "lock").open("a") as mutex:
                        fcntl.flock(mutex, fcntl.LOCK_EX)
                        response = handle(request, uid, account.pw_gid)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, AttributeError):
                    response = {"error": "Vault unavailable. Check the disk configuration."}
                try:
                    conn.sendall(json.dumps(response).encode() + b"\n")
                except OSError:
                    pass


if __name__ == "__main__":
    main()
