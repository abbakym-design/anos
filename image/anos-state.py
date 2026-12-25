#!/usr/bin/python3
"""ANOS state layer: постоянный overlayfs поверх корня.

После разблокировки Сейфа появляется /run/anos-vault/session/data; path-юнит
anos-state.path запускает `anos-state apply`, который монтирует overlayfs для
/etc, /usr, /var, /home и /opt. Верхние слои лежат на носителе прошивки в
/run/anos-firmware/ANOS/state и переживают перезагрузки (пока Сейф открыт,
носитель примонтирован на запись).

Команды:
  apply              смонтировать слои (идемпотентно)
  detach             снять слои перед блокировкой Сейфа
  status             JSON: состояние слоёв и снимков
  snapshot [NAME]    снимок верхних слоёв
  snapshots          список снимков
  restore NAME       откатить state-слой к снимку NAME
"""

import glob
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time

STATE = os.environ.get("ANOS_STATE_DIR", "/run/anos-firmware/ANOS/state")
LAYERS = ("etc", "usr", "var", "home", "opt")
SNAP_RE = re.compile(r"[A-Za-z0-9_.-]{1,80}")


def run(argv, check=True):
    result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and result.returncode:
        raise RuntimeError("%s: %s" % (" ".join(argv), result.stderr.strip() or result.returncode))
    return result


def _unescape(value):
    return (value.replace("\\040", " ")
                 .replace("\\011", "\t")
                 .replace("\\012", "\n")
                 .replace("\\134", "\\"))


def mount_types():
    result = {}
    with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as stream:
        for line in stream:
            fields = line.split()
            if "-" not in fields:
                continue
            sep = fields.index("-")
            result.setdefault(_unescape(fields[4]), set()).add(fields[sep + 1])
    return result


def layer_paths(name):
    base = os.path.join(STATE, "layers", name)
    return os.path.join(base, "upper"), os.path.join(base, "work")


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def prune_system_shadow():
    """Do not let an old state-upper copy shadow system scripts in /opt/anos/bin.

    These files are part of the signed root, never user data.  A stale copy
    from an earlier root made v100 run the v99 updater and lose the full-root
    fallback.  Remove it before the overlay is mounted so dentry caches see
    the new generation from the first lookup.
    """
    path = os.path.join(STATE, "layers", "opt", "upper", "anos", "bin")
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
        sync_directory(os.path.dirname(path))


def layer_status():
    types = mount_types()
    out = {}
    for name in LAYERS:
        target = "/" + name
        upper, _ = layer_paths(name)
        out[name] = {
            "target": target,
            "mounted": "overlay" in types.get(target, set()),
            "upper": upper,
            "upperExists": os.path.isdir(upper),
        }
    return out


def snapshots():
    directory = os.path.join(STATE, "snapshots")
    result = []
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        return result
    for name in names:
        if not name.endswith(".tar.gz"):
            continue
        path = os.path.join(directory, name)
        try:
            info = os.stat(path)
        except OSError:
            continue
        result.append({"name": name[:-7], "bytes": info.st_size, "time": int(info.st_mtime)})
    return result


def restore_machine_id():
    """После overlay /etc скрывается tmpfs-монт /etc/machine-id (systemd.volatile=state).

    Возвращаем актуальный /run/machine-id на место bind-монтом, чтобы systemd и
    сервисы не увидели 'uninitialized'.
    """
    try:
        with open("/run/machine-id") as stream:
            current = stream.read().strip()
    except OSError:
        return
    if not current:
        return
    try:
        with open("/etc/machine-id") as stream:
            existing = stream.read().strip()
    except OSError:
        existing = ""
    if existing == current:
        return
    result = run(["mount", "--bind", "/run/machine-id", "/etc/machine-id"], check=False)
    if result.returncode:
        print("anos-state: cannot bind machine-id: %s" % result.stderr.strip(), flush=True)
        return
    run(["mount", "-o", "remount,bind,ro", "/etc/machine-id"], check=False)


def start_state_units():
    """Запустить юниты, включённые через state-слой (их symlink лежит в upper)."""
    started = []
    prefix = os.path.join(STATE, "layers", "etc", "upper")
    for wants in glob.glob("/etc/systemd/system/*.wants"):
        for entry in glob.glob(os.path.join(wants, "*")):
            name = os.path.basename(entry)
            if "@" in name:
                continue
            rel = os.path.relpath(entry, "/etc/systemd/system")
            if not os.path.lexists(os.path.join(prefix, "systemd/system", rel)):
                continue
            if run(["systemctl", "is-active", "--quiet", name], check=False).returncode == 0:
                continue
            result = run(["systemctl", "start", "--no-block", name], check=False)
            started.append({"unit": name, "rc": result.returncode})
            if result.returncode:
                print("anos-state: start %s: %s" % (name, result.stderr.strip()), flush=True)
    return started


def apply():
    os.makedirs(STATE, exist_ok=True)
    os.chmod(STATE, 0o700)
    run(["modprobe", "overlay"], check=False)
    types = mount_types()
    if "overlay" not in types.get("/opt", set()):
        prune_system_shadow()
    for name in LAYERS:
        target = "/" + name
        if "overlay" in types.get(target, set()):
            continue
        upper, work = layer_paths(name)
        os.makedirs(upper, mode=0o700, exist_ok=True)
        os.makedirs(work, mode=0o700, exist_ok=True)
        # Корень верхнего слоя задаёт права каталога в merged-виде overlayfs:
        # он обязан совпадать с нижним (иначе /opt, /usr станут 0700 для kiosk).
        target_stat = os.stat(target)
        os.chmod(upper, stat.S_IMODE(target_stat.st_mode))
        os.chown(upper, target_stat.st_uid, target_stat.st_gid)
        result = run(
            ["mount", "-t", "overlay", "overlay", "-o",
             "lowerdir=%s,upperdir=%s,workdir=%s" % (target, upper, work), target],
            check=False,
        )
        if result.returncode:
            print("anos-state: mount %s: %s" % (target, result.stderr.strip()), flush=True)
            return 1

    restore_machine_id()
    run(["systemctl", "daemon-reload"], check=False)
    started = start_state_units()
    print(json.dumps({"ok": True, "layers": layer_status(), "started": started}, ensure_ascii=False), flush=True)
    return 0


def detach():
    """Снять overlay-слои: без этого carrier нельзя перевести обратно в ro."""
    types = mount_types()
    for name in reversed(LAYERS):
        target = "/" + name
        if "overlay" not in types.get(target, set()):
            continue
        result = run(["umount", target], check=False)
        if result.returncode:
            run(["umount", "-l", target], check=False)
    run(["systemctl", "daemon-reload"], check=False)
    print(json.dumps({"ok": True, "layers": layer_status()}, ensure_ascii=False), flush=True)
    return 0


def snapshot(name=None):
    if name is None:
        name = time.strftime("%Y%m%d-%H%M%S")
    if not SNAP_RE.fullmatch(name):
        raise SystemExit("anos-state: имя снимка: [A-Za-z0-9_.-]{1,80}")
    directory = os.path.join(STATE, "snapshots")
    os.makedirs(directory, mode=0o700, exist_ok=True)
    path = os.path.join(directory, name + ".tar.gz")
    if os.path.lexists(path):
        raise SystemExit("anos-state: снимок уже существует: %s" % name)
    with tarfile.open(path, "w:gz") as archive:
        for layer in LAYERS:
            upper, _ = layer_paths(layer)
            if os.path.isdir(upper):
                archive.add(upper, arcname="layers/%s/upper" % layer)
    print(path)
    return 0



def restore(name):
    """Откатить state-слой к снимку: detach → заменить upper-слои → apply."""
    if not SNAP_RE.fullmatch(name):
        raise SystemExit("anos-state: имя снимка: [A-Za-z0-9_.-]{1,80}")
    archive_path = os.path.join(STATE, "snapshots", name + ".tar.gz")
    if not os.path.isfile(archive_path):
        raise SystemExit("anos-state: снимок не найден: %s" % name)
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        if not members:
            raise SystemExit("anos-state: пустой снимок")
        for member in members:
            parts = member.name.split("/")
            if (len(parts) < 3 or parts[0] != "layers" or parts[1] not in LAYERS
                    or parts[2] != "upper" or member.islnk()):
                raise SystemExit("anos-state: недопустимый элемент снимка: %s" % member.name)
            if member.issym():
                target = member.linkname or ""
                if target.startswith("/"):
                    if not any(target == "/" + layer or target.startswith("/" + layer + "/")
                               for layer in LAYERS):
                        raise SystemExit("anos-state: ссылка снимка вне слоёв: %s -> %s"
                                         % (member.name, target))
                else:
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(member.name), target))
                    if resolved.startswith(".."):
                        raise SystemExit("anos-state: ссылка снимка наружу: %s -> %s"
                                         % (member.name, target))

    detach()
    layers_dir = os.path.join(STATE, "layers")
    backup_dir = os.path.join(STATE, "layers.before-restore")
    if os.path.exists(backup_dir):
        shutil.rmtree(backup_dir)
    if os.path.isdir(layers_dir):
        os.rename(layers_dir, backup_dir)
    os.makedirs(layers_dir, mode=0o755, exist_ok=True)
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            archive.extractall(STATE)
        result = apply()
    except Exception:
        shutil.rmtree(layers_dir, ignore_errors=True)
        if os.path.isdir(backup_dir):
            os.rename(backup_dir, layers_dir)
        apply()
        raise
    if result != 0:
        raise SystemExit("anos-state: restore: apply вернул %s" % result)
    shutil.rmtree(backup_dir, ignore_errors=True)
    print(json.dumps({"restored": name, "layers": layer_status()}, ensure_ascii=False), flush=True)
    return 0

def show_status():
    print(json.dumps({"state": STATE, "layers": layer_status(), "snapshots": snapshots()},
                     ensure_ascii=False, indent=2))
    return 0


def main(argv):
    command = argv[1] if len(argv) > 1 else "status"
    if command == "apply":
        return apply()
    if command == "detach":
        return detach()
    if command == "status":
        return show_status()
    if command == "snapshot":
        return snapshot(argv[2] if len(argv) > 2 else None)
    if command == "restore":
        if len(argv) < 3:
            raise SystemExit("использование: anos-state restore NAME")
        return restore(argv[2])
    if command == "snapshots":
        print(json.dumps(snapshots(), ensure_ascii=False, indent=2))
        return 0
    print("использование: anos-state {apply|detach|status|snapshot [NAME]|snapshots|restore NAME}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except RuntimeError as error:
        print("anos-state: %s" % error, file=sys.stderr)
        sys.exit(1)
