#!/usr/bin/python3
"""Облачный конфигуратор состояния ANOS (прототип, WebDAV).

Хранит версии state-слоя в WebDAV-облаке (учётные данные из webdav.json):
  /anos-config/state-NNNN-<name>.tar.gz
  /anos-config/manifest-NNNN.json · manifest.json
  /anos-config/manifest.json

Команды:
  push [NAME]      снимок state-слоя → облако новой версией
  list             показать версии в облаке и последний manifest
  pull N           скачать версию N в локальные снимки (cloud-vN.tar.gz)
  restore N        скачать версию N и восстановить state-слой
  status           текущий облачный manifest и локальные снимки
  enable | disable включить/выключить облачный конфигуратор (opt-in)
"""

import base64
import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlsplit

STATE = os.environ.get("ANOS_STATE_DIR", "/run/anos-firmware/ANOS/state")
CREDENTIALS = os.environ.get("ANOS_CLOUD_CREDENTIALS", "/run/anos-vault/session/data/webdav.json")
CLOUD_CONFIG = os.environ.get("ANOS_CLOUD_CONFIG", "/run/anos-vault/session/data/cloud-config.json")
PREFIX = "anos-config"
DAV = "{DAV:}"
SNAPSHOT_RE = re.compile(r"^state-(\d{4,})-(.+)\.tar\.gz$")
APPLIED = os.path.join(STATE, "cloud-applied.json")
REQUEST_TIMEOUT = float(os.environ.get("ANOS_CLOUD_TIMEOUT", "60"))
KEYS_DIR = os.environ.get("ANOS_CLOUD_KEY_DIR", os.path.join(os.path.dirname(CREDENTIALS), "cloud-keys"))
PRIVATE_KEY = os.path.join(KEYS_DIR, "ed25519.pem")
PUBLIC_KEY = os.path.join(KEYS_DIR, "ed25519.pub.pem")


def _openssl(args, check=True):
    result = subprocess.run(["openssl", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and result.returncode:
        raise SystemExit("anos-cloud-config: openssl: %s"
                         % result.stderr.decode("utf-8", "replace").strip()[:200])
    return result


def ensure_keypair():
    """Ключ устройства (Ed25519) в Сейфе: приватный не покидает устройство."""
    os.makedirs(KEYS_DIR, mode=0o700, exist_ok=True)
    if not os.path.isfile(PRIVATE_KEY):
        _openssl(["genpkey", "-algorithm", "ED25519", "-out", PRIVATE_KEY])
        os.chmod(PRIVATE_KEY, 0o600)
    if not os.path.isfile(PUBLIC_KEY):
        _openssl(["pkey", "-in", PRIVATE_KEY, "-pubout", "-out", PUBLIC_KEY])


def sign_manifest(raw):
    ensure_keypair()
    with tempfile.TemporaryDirectory() as directory:
        source = os.path.join(directory, "manifest.json")
        signature = os.path.join(directory, "manifest.sig")
        with open(source, "wb") as stream:
            stream.write(raw)
        _openssl(["pkeyutl", "-sign", "-rawin", "-inkey", PRIVATE_KEY,
                  "-in", source, "-out", signature])
        with open(signature, "rb") as stream:
            return stream.read()


def verify_manifest(raw, signature):
    if not os.path.isfile(PUBLIC_KEY) or not signature:
        return False
    with tempfile.TemporaryDirectory() as directory:
        source = os.path.join(directory, "manifest.json")
        sigfile = os.path.join(directory, "manifest.sig")
        with open(source, "wb") as stream:
            stream.write(raw)
        with open(sigfile, "wb") as stream:
            stream.write(signature)
        result = _openssl(["pkeyutl", "-verify", "-pubin", "-inkey", PUBLIC_KEY,
                           "-rawin", "-in", source, "-sigfile", sigfile], check=False)
        return result.returncode == 0


def _load():
    with open(CREDENTIALS, "r", encoding="utf-8") as stream:
        data = json.load(stream)
    url = str(data.get("url") or "").rstrip("/")
    if not url.startswith(("https://", "http://")):
        raise SystemExit("anos-cloud-config: нет URL WebDAV в %s" % CREDENTIALS)
    return url, str(data.get("user") or ""), str(data.get("password") or "")


_CONNECTION = None


def _connection():
    global _CONNECTION
    if _CONNECTION is None:
        _CONNECTION = _load()
    return _CONNECTION


def is_enabled():
    """Облачный конфигуратор включается только явным выбором пользователя."""
    try:
        with open(CLOUD_CONFIG, "r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("enabled") is True


def set_enabled(value):
    os.makedirs(os.path.dirname(CLOUD_CONFIG), exist_ok=True)
    record = {"enabled": bool(value), "updatedAt": int(time.time())}
    pending = CLOUD_CONFIG + ".tmp"
    with open(pending, "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False)
    os.replace(pending, CLOUD_CONFIG)
    print("облачный конфигуратор %s" % ("включён" if value else "выключен"))
    return 0


def _context():
    context = ssl.create_default_context()
    try:
        context.load_verify_locations("/run/anos-ac23-ca.pem")
    except (OSError, ssl.SSLError):
        pass
    # Лабораторный стенд: самоподписанный сертификат облака.
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _url(path):
    url, _, _ = _connection()
    parts = [quote(part) for part in path.strip("/").split("/") if part]
    return url + "/" + PREFIX + "/" + "/".join(parts)


def _auth():
    _, user, password = _connection()
    token = base64.b64encode(("%s:%s" % (user, password)).encode("utf-8")).decode("ascii")
    return {"Authorization": "Basic " + token}


def request(method, path, data=None, depth=None, accept_status=()):
    headers = dict(_auth())
    if depth is not None:
        headers["Depth"] = str(depth)
    if data is not None:
        headers["Content-Length"] = str(len(data))
    req = urllib.request.Request(_url(path), data=data, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=_context()))
    try:
        response = opener.open(req, timeout=REQUEST_TIMEOUT)
        status, body, headers = response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        status, body, headers = error.code, error.read(), error.headers
    if status not in (200, 201, 204, 207) and status not in accept_status:
        raise SystemExit("anos-cloud-config: %s %s → HTTP %s: %s"
                         % (method, path, status, body[:200].decode("utf-8", "replace")))
    return status, body


def ensure_collection():
    status, _ = request("MKCOL", "", accept_status=(405,))
    return status


def list_remote():
    _, body = request("PROPFIND", "", depth="1")
    root = ET.fromstring(body)
    items = []
    for response in root.findall(DAV + "response"):
        href = response.findtext(DAV + "href") or ""
        name = unquote(urlsplit(href).path.rstrip("/").split("/")[-1])
        if not name:
            continue
        size = None
        for prop in response.findall(DAV + "propstat"):
            text = prop.findtext(DAV + "prop/" + DAV + "getcontentlength")
            if text and text.isdigit():
                size = int(text)
        items.append({"name": name, "size": size})
    return items


def _manifest_name(version):
    return "manifest-%04d.json" % version


def snapshot_name():
    result = subprocess.run(
        ["/usr/bin/python3", "-B", "/opt/anos/bin/anos-state.py", "snapshot"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if result.returncode:
        raise SystemExit("anos-cloud-config: не удалось сделать снимок: %s" % result.stderr.strip())
    path = result.stdout.strip().splitlines()[-1].strip()
    return os.path.basename(path)[:-7]


def push(name=None):
    ensure_collection()
    if not name:
        name = snapshot_name()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name):
        raise SystemExit("anos-cloud-config: недопустимое имя снимка")
    local = os.path.join(STATE, "snapshots", name + ".tar.gz")
    if not os.path.isfile(local):
        raise SystemExit("anos-cloud-config: локальный снимок не найден: %s" % local)
    with open(local, "rb") as stream:
        blob = stream.read()
    digest = hashlib.sha256(blob).hexdigest()
    versions = [int(m.group(1)) for m in (SNAPSHOT_RE.match(i["name"]) for i in list_remote()) if m]
    version = max(versions, default=0) + 1
    remote_name = "state-%04d-%s.tar.gz" % (version, name)
    request("PUT", remote_name, data=blob)
    manifest = {
        "format": 1,
        "version": version,
        "snapshot": remote_name,
        "sha256": digest,
        "size": len(blob),
        "localName": name,
        "created": int(time.time()),
        "hostname": socket.gethostname(),
        "kind": "anos-state-snapshot",
    }
    raw = (json.dumps(manifest, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    signature = sign_manifest(raw)
    request("PUT", _manifest_name(version), data=raw)
    request("PUT", _manifest_name(version) + ".sig", data=signature)
    request("PUT", "manifest.json", data=raw)
    request("PUT", "manifest.json.sig", data=signature)
    with open(os.path.join(STATE, "cloud-last.json"), "w", encoding="utf-8") as stream:
        stream.write(raw.decode("utf-8"))
    _save_applied(manifest)
    print(json.dumps({"pushed": version, "snapshot": remote_name, "sha256": digest,
                      "size": len(blob)}, ensure_ascii=False))
    return version


def versions():
    result = []
    for item in list_remote():
        match = SNAPSHOT_RE.match(item["name"])
        if match:
            result.append({"version": int(match.group(1)), "name": item["name"],
                           "size": item["size"]})
    result.sort(key=lambda row: row["version"])
    return result


def show_list():
    rows = versions()
    for row in rows:
        print("%4d  %-40s %8s" % (row["version"], row["name"], row["size"]))
    if not rows:
        print("(в облаке нет версий состояния)")
    try:
        _, body = request("GET", "manifest.json")
        manifest = json.loads(body.decode("utf-8"))
        print("последний manifest: version=%s snapshot=%s sha256=%s"
              % (manifest.get("version"), manifest.get("snapshot"), manifest.get("sha256")))
    except SystemExit:
        pass


def pull(version):
    try:
        _, body = request("GET", _manifest_name(int(version)))
        _, signature = request("GET", _manifest_name(int(version)) + ".sig")
    except SystemExit:
        raise SystemExit("anos-cloud-config: manifest для версии %s не найден" % version)
    if not verify_manifest(body, signature):
        raise SystemExit("anos-cloud-config: подпись manifest недействительна (версия %s)" % version)
    manifest = json.loads(body.decode("utf-8"))
    _, blob = request("GET", manifest["snapshot"])
    digest = hashlib.sha256(blob).hexdigest()
    if digest != manifest.get("sha256"):
        raise SystemExit("anos-cloud-config: sha256 снимка не совпал")
    directory = os.path.join(STATE, "snapshots")
    os.makedirs(directory, mode=0o700, exist_ok=True)
    name = "cloud-v%04d" % int(version)
    path = os.path.join(directory, name + ".tar.gz")
    pending = path + ".tmp"
    with open(pending, "wb") as stream:
        stream.write(blob)
    os.replace(pending, path)
    print(json.dumps({"downloaded": path, "name": name, "version": int(version),
                      "sha256": digest, "size": len(blob)}, ensure_ascii=False))
    return name


def restore(version):
    name = pull(version)
    result = subprocess.run(
        ["/usr/bin/python3", "-B", "/opt/anos/bin/anos-state.py", "restore", name],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    sys.stdout.write(result.stdout)
    if result.returncode:
        raise SystemExit("anos-cloud-config: restore завершился с кодом %s" % result.returncode)


def show_status():
    try:
        _, body = request("GET", "manifest.json")
        print(body.decode("utf-8").strip())
    except SystemExit:
        print("облачный manifest недоступен")
    directory = os.path.join(STATE, "snapshots")
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        names = []
    print("локальные снимки:", ", ".join(n[:-7] for n in names if n.endswith(".tar.gz")) or "(нет)")



def _load_applied():
    try:
        with open(APPLIED, "r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return {}


def _save_applied(manifest):
    record = {"version": int(manifest.get("version") or 0),
              "sha256": manifest.get("sha256"),
              "snapshot": manifest.get("snapshot"),
              "appliedAt": int(time.time())}
    pending = APPLIED + ".tmp"
    with open(pending, "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False)
    os.replace(pending, APPLIED)


def reconcile():
    """Авто-примирение: если в облаке версия новее применённой — восстановить её.

    Облако недоступно/ошибка — тихо остаёмся на локальном состоянии.
    """
    try:
        _, body = request("GET", "manifest.json")
        _, signature = request("GET", "manifest.json.sig")
    except FileNotFoundError:
        print("reconcile: облако не настроено (нет учётных данных WebDAV)",
              file=sys.stderr, flush=True)
        return 0
    except SystemExit as error:
        print("reconcile: подпись manifest отсутствует — отклонено (%s)" % (error,),
              file=sys.stderr, flush=True)
        return 0
    except (ValueError, OSError, urllib.error.URLError) as error:
        print("reconcile: облако недоступно: %s" % (error,), file=sys.stderr, flush=True)
        return 0
    if not verify_manifest(body, signature):
        print("reconcile: подпись manifest недействительна — отклонено",
              file=sys.stderr, flush=True)
        return 0
    try:
        manifest = json.loads(body.decode("utf-8"))
    except ValueError:
        print("reconcile: manifest не JSON — отклонено", file=sys.stderr, flush=True)
        return 0
    version = int(manifest.get("version") or 0)
    applied = int(_load_applied().get("version") or 0)
    if version <= applied:
        print("reconcile: актуально (версия %s)" % applied, flush=True)
        return 0
    print("reconcile: облако новее (%s > %s), применяю" % (version, applied), flush=True)
    try:
        name = pull(version)
        result = subprocess.run(
            ["/usr/bin/python3", "-B", "/opt/anos/bin/anos-state.py", "restore", name],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if result.returncode:
            print("reconcile: restore rc=%s: %s" % (result.returncode, result.stdout[-500:]),
                  file=sys.stderr, flush=True)
            return 0
        _save_applied(manifest)
        print("reconcile: применена облачная версия %s" % version, flush=True)
    except (SystemExit, OSError, ValueError) as error:
        print("reconcile: ошибка: %s" % error, file=sys.stderr, flush=True)
    return 0

def main(argv):
    command = argv[1] if len(argv) > 1 else "status"
    if command == "enable":
        return set_enabled(True)
    if command == "disable":
        return set_enabled(False)
    if command == "status" and not is_enabled():
        print("облачный конфигуратор выключен — включить: anos-cloud-config enable")
        return 0
    if command != "status" and not is_enabled():
        if command == "reconcile":
            return 0
        print("облачный конфигуратор не включён — включите: anos-cloud-config enable",
              file=sys.stderr)
        return 2
    if command == "push":
        push(argv[2] if len(argv) > 2 else None)
    elif command == "list":
        show_list()
    elif command == "pull":
        if len(argv) < 3:
            raise SystemExit("использование: anos-cloud-config pull N")
        pull(int(argv[2]))
    elif command == "restore":
        if len(argv) < 3:
            raise SystemExit("использование: anos-cloud-config restore N")
        restore(int(argv[2]))
    elif command == "reconcile":
        reconcile()
    elif command == "status":
        show_status()
    else:
        print("использование: anos-cloud-config {enable|disable|push [NAME]|list|pull N|restore N|reconcile|status}",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (urllib.error.URLError, ssl.SSLError, OSError, ValueError, KeyError) as error:
        print("anos-cloud-config: %s" % error, file=sys.stderr)
        sys.exit(1)
