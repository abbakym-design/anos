#!/usr/bin/python3
"""Обновление базового образа ANOS (kernel + initrd + root) через подписанный A/B.

Автопроверка: `anos-update check --quiet` (таймер systemd).
Ручной запуск: `anos-update install` → скачать пакет, проверить подпись manifest
и arm-delta во временный слот. Перезагрузка — вручную; подтверждение слота
делает anos-slot-confirm после локальной готовности UI (ui-ready), откат — обычный A/B trial.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

CARRIER = Path(os.environ.get("ANOS_UPDATE_CARRIER", "/run/anos-firmware"))
SLOTS = CARRIER / "ANOS" / "slots"
PUBLIC_KEY = Path(os.environ.get("ANOS_UPDATE_PUBLIC_KEY", "/etc/anos/firmware-release.pem"))
CONFIG = Path(os.environ.get("ANOS_UPDATE_CONFIG", "/etc/anos/update.json"))
STATUS = Path(os.environ.get("ANOS_UPDATE_STATUS", "/run/anos-update-status.json"))
FIRMWARE = os.environ.get("ANOS_UPDATE_FIRMWARE_PACKAGE", "/opt/anos/bin/firmware-package")
GENERATION = re.compile(r"^[a-f0-9]{64}$")
CONFIG_FIELDS = {"url", "user", "password"}


def _context():
    # Production updates use the system CA store and verify the hostname.
    return ssl.create_default_context()


def _read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return default


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".tmp")
    with open(pending, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True)
        stream.write("\n")
    os.replace(pending, path)


def read_boot_config():
    try:
        raw = (SLOTS / "boot.cfg").read_text(encoding="utf-8")
    except OSError:
        return None, None
    active = re.search(r"^# active=([a-f0-9]{64})$", raw, re.M)
    candidate = re.search(r"^# candidate=([a-f0-9]{64})$", raw, re.M)
    return (active.group(1) if active else None,
            candidate.group(1) if candidate else None)


def _version(generation):
    if not generation or not GENERATION.fullmatch(generation):
        return None
    manifest = _read_json(SLOTS / generation / "manifest.json")
    if not isinstance(manifest, dict):
        return None
    value = manifest.get("version")
    return value if isinstance(value, int) and value > 0 else None


def running_generation():
    try:
        args = Path("/proc/cmdline").read_text().split()
    except OSError:
        return None
    generations = [arg.split("=", 1)[1] for arg in args if arg.startswith("anos.generation=")]
    return generations[0] if len(generations) == 1 else None


def state():
    active, candidate = read_boot_config()
    running = running_generation()
    result = {
        "active": active,
        "activeVersion": _version(active),
        "candidate": candidate,
        "candidateVersion": _version(candidate),
        "running": running,
        "runningVersion": _version(running) if running else None,
    }
    saved = _read_json(STATUS, {})
    if isinstance(saved, dict):
        result["lastCheck"] = saved
    return result


def _config():
    data = _read_json(CONFIG)
    if not isinstance(data, dict) or not isinstance(data.get("url"), str) or not data["url"].strip():
        return None
    return {key: data[key] for key in CONFIG_FIELDS if key in data}


def _resolve(source):
    if source:
        return {"url": source, "user": "", "password": ""}
    return _config()


def _fetch(source, name):
    """Fetch a relative file from an HTTP(S) directory or a local directory."""
    base = source["url"].rstrip("/")
    if base.startswith(("http://", "https://")):
        url = base + "/" + name
        request = urllib.request.Request(url)
        if source.get("user"):
            import base64
            token = base64.b64encode(("%s:%s" % (source["user"], source.get("password", ""))).encode()).decode()
            request.add_header("Authorization", "Basic " + token)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                             urllib.request.HTTPSHandler(context=_context()))
        with opener.open(request, timeout=30) as response:
            return response.read()
    path = Path(base) / name
    return path.read_bytes()


def _download(source, name, destination):
    destination = Path(destination)
    base = source["url"].rstrip("/")
    if not base.startswith(("http://", "https://")):
        shutil.copyfile(Path(base) / name, destination)
        return
    url = base + "/" + name
    request = urllib.request.Request(url)
    if source.get("user"):
        import base64
        token = base64.b64encode(("%s:%s" % (source["user"], source.get("password", ""))).encode()).decode()
        request.add_header("Authorization", "Basic " + token)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=_context()))
    with opener.open(request, timeout=120) as response, open(destination, "wb") as output:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)


def _verify_signature(raw, signature):
    if len(signature) != 64:
        return False
    with tempfile.TemporaryDirectory(prefix="anos-update-sig-") as work:
        manifest = Path(work) / "manifest.json"
        sig = Path(work) / "manifest.sig"
        manifest.write_bytes(raw)
        sig.write_bytes(signature)
        result = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(PUBLIC_KEY),
             "-rawin", "-in", str(manifest), "-sigfile", str(sig)],
            capture_output=True,
        )
        return result.returncode == 0


def _channel_pointer(source):
    """Switch `source` to an immutable versioned release if channel.json exists."""
    try:
        raw = _fetch(source, "channel.json")
    except (OSError, urllib.error.URLError):
        return None
    try:
        value = json.loads(raw.decode("utf-8"))
        base = value["base"]
        expected = value["manifest_sha256"]
        if (value.get("format") != 1 or not isinstance(base, str)
                or not base.startswith(("https://", "http://"))
                or not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected)):
            raise ValueError("bad channel.json")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        raise SystemExit("anos-update: некорректный channel.json")
    source["url"] = base
    return expected


def _remote_manifest(source):
    channel_sha = _channel_pointer(source)
    try:
        raw = _fetch(source, "manifest.json")
        signature = _fetch(source, "manifest.sig")
    except (OSError, urllib.error.URLError, ValueError) as error:
        raise SystemExit("anos-update: не удалось получить manifest: %s" % error)
    if channel_sha is not None and hashlib.sha256(raw).hexdigest() != channel_sha:
        raise SystemExit("anos-update: manifest не совпадает с channel.json — отклонено")
    if not _verify_signature(raw, signature):
        raise SystemExit("anos-update: подпись manifest недействительна — отклонено")
    try:
        value = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise SystemExit("anos-update: manifest не JSON")
    if not isinstance(value, dict) or not isinstance(value.get("version"), int):
        raise SystemExit("anos-update: manifest без version")
    return raw, signature, value


def cmd_check(quiet=False, source_url=None):
    source = _resolve(source_url)
    current = state()
    if source is None:
        if not quiet:
            print("anos-update: источник обновлений не настроен (%s)" % CONFIG)
        _write_json(STATUS, {"checkedAt": int(time.time()), "status": "unconfigured"})
        return 0
    raw, signature, manifest = _remote_manifest(source)
    version = manifest["version"]
    active_version = current.get("activeVersion") or 0
    if version > active_version:
        result = {"checkedAt": int(time.time()), "status": "available",
                  "version": version, "activeVersion": active_version}
        message = "Доступно обновление ANOS: v%d (установлено v%d)." % (version, active_version)
    elif version == active_version:
        result = {"checkedAt": int(time.time()), "status": "current",
                  "version": version, "activeVersion": active_version}
        message = "ANOS: обновлений нет (v%d)." % active_version
    else:
        result = {"checkedAt": int(time.time()), "status": "older", "version": version,
                  "activeVersion": active_version}
        message = "На сервере версия v%d старше установленной v%d." % (version, active_version)
    _write_json(STATUS, result)
    if not quiet or result["status"] == "available":
        print(message)
    return 0


def _state_snapshot(version):
    """Save the state layer before changing the system; failure aborts update."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    result = subprocess.run(
        ["/usr/bin/python3", "-B", "/opt/anos/bin/anos-state.py", "snapshot",
         "pre-update-v%d-%s" % (version, stamp)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=180, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-500:] or "state snapshot failed")
    return result.stdout.strip()


def cmd_install(source_url=None):
    source = _resolve(source_url)
    if source is None:
        raise SystemExit("anos-update: источник обновлений не настроен (%s)" % CONFIG)
    active, candidate = read_boot_config()
    if not active:
        raise SystemExit("anos-update: слоты не найдены")
    if candidate:
        raise SystemExit("anos-update: уже есть кандидат — перезагрузите или отмените его")
    active_version = _version(active) or 0
    raw, signature, manifest = _remote_manifest(source)
    if manifest["version"] <= active_version:
        print("ANOS: обновлений нет (v%d)." % active_version)
        return 0
    # Safety copy of the state layer before every update. The automatic state
    # guard separately backs up conflicting app files; this snapshot covers
    # the whole `/etc /usr /var /home /opt` state for an explicit rollback.
    try:
        snapshot_path = _state_snapshot(manifest["version"])
        print("ANOS: снимок state перед обновлением: " + snapshot_path)
    except (OSError, subprocess.SubprocessError, RuntimeError) as error:
        raise SystemExit("anos-update: не удалось сохранить снимок state — обновление отменено: %s" % error)
    with tempfile.TemporaryDirectory(prefix=".anos-update-", dir=str(CARRIER)) as work:
        package = Path(work)
        (package / "manifest.json").write_bytes(raw)
        (package / "manifest.sig").write_bytes(signature)
        for name in ("vmlinuz", "initrd.img"):
            _download(source, name, package / name)
        delta_ok = False
        try:
            _download(source, "root.delta.gz", package / "root.delta.gz")
            delta_ok = True
        except (OSError, urllib.error.URLError):
            pass
        result = None
        if delta_ok:
            result = subprocess.run(
                [FIRMWARE, "arm-delta", str(CARRIER), str(package), str(PUBLIC_KEY)],
                text=True, stderr=subprocess.PIPE)
        if result is None or result.returncode:
            # A block delta is relative to one exact previous root.  A device
            # that skipped releases must still be able to update: fall back to
            # the complete signed root (published compressed by stable).
            if delta_ok:
                print("ANOS: дельта не подошла к активной версии — пробую полный образ.")
            try:
                _download(source, "root.ext4.zst", package / "root.ext4.zst")
            except (OSError, urllib.error.URLError) as error:
                if delta_ok:
                    raise SystemExit("anos-update: дельта не подошла, полного образа нет: %s" % error)
                raise
            try:
                subprocess.run(
                    ["zstd", "-d", "-q", "-f", "-o", str(package / "root.ext4"),
                     str(package / "root.ext4.zst")], check=True)
            except (OSError, subprocess.CalledProcessError) as error:
                raise SystemExit("anos-update: не удалось распаковать полный образ: %s" % error)
            # Staging needs another full-size root.  The compressed copy is no
            # longer needed and its ~0.8 GB is what makes 6 GB carrier fit.
            try:
                (package / "root.ext4.zst").unlink()
            except OSError:
                pass
            result = subprocess.run(
                [FIRMWARE, "arm", str(CARRIER), str(package), str(PUBLIC_KEY)],
                text=True, stderr=subprocess.PIPE)
        if result.returncode:
            detail = (result.stderr or "").strip().splitlines()
            raise SystemExit("anos-update: firmware-package вернул %d%s" % (
                result.returncode, (": " + detail[-1]) if detail else ""))
    print("Кандидат v%d подготовлен. Перезагрузите устройство и введите PIN; "
          "после успешного запуска слот подтвердится, иначе вернётся v%d."
          % (manifest["version"], active_version))
    return 0


def cmd_status():
    print(json.dumps(state(), ensure_ascii=False, indent=2))
    return 0


def cmd_cancel():
    return subprocess.run([FIRMWARE, "cancel", str(CARRIER)], check=False).returncode


def main(argv):
    parser = argparse.ArgumentParser(prog="anos-update")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("status")
    p = sub.add_parser("check")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--source")
    p = sub.add_parser("install")
    p.add_argument("--source")
    sub.add_parser("cancel")
    args = parser.parse_args(argv[1:])
    if args.command == "status":
        return cmd_status()
    if args.command == "check":
        return cmd_check(args.quiet, args.source)
    if args.command == "install":
        return cmd_install(args.source)
    if args.command == "cancel":
        return cmd_cancel()
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
