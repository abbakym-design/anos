#!/usr/bin/python3
"""Настройка печати ANOS по IPP без драйверов.

Конфигурация хранится в state-слое: /etc/anos/printer.json.

Команды:
  discover                 найти IPP-принтеры в сети (avahi-browse)
  set URI [--name NAME]    проверить IPP-принтер и сохранить как принтер ANOS
  status                   показать сохранённый принтер и его доступность
  test                     напечатать тестовую страницу (temporary PDF)
  print FILE               отправить PDF на сохранённый принтер
  clear                    удалить настройку
"""

import argparse
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

CONFIG = os.environ.get("ANOS_PRINTER_CONFIG", "/etc/anos/printer.json")


def _attr(tag, name, value):
    if isinstance(value, str):
        value = value.encode("utf-8")
    key = name.encode("utf-8")
    return struct.pack(">BH", tag, len(key)) + key + struct.pack(">H", len(value)) + value


def _message(operation, rid, uri, fields=(), data=b""):
    out = bytearray(struct.pack(">BBHI", 1, 1, operation, rid))
    out += b"\x01"
    out += _attr(0x47, "attributes-charset", "utf-8")
    out += _attr(0x48, "attributes-natural-language", "ru")
    out += _attr(0x45, "printer-uri", uri)
    for tag, name, value in fields:
        out += _attr(tag, name, value)
    out += b"\x03"
    out += data
    return bytes(out)


def _parse(body, rid):
    if len(body) < 9 or struct.unpack(">I", body[4:8])[0] != rid:
        raise SystemExit("anos-printer: принтер не принял запрос IPP")
    status = struct.unpack(">H", body[2:4])[0]
    if status >= 0x0400:
        raise SystemExit("anos-printer: IPP status 0x%04x" % status)
    index = 8
    attribute = ""
    result = {}
    wanted = {"printer-name", "document-format-supported", "printer-is-accepting-jobs", "job-id"}
    while index < len(body):
        tag = body[index]
        index += 1
        if tag == 3:
            break
        if tag < 0x10:
            attribute = ""
            continue
        if index + 2 > len(body):
            break
        length = struct.unpack(">H", body[index:index + 2])[0]
        index += 2
        key = body[index:index + length]
        index += length
        if index + 2 > len(body):
            break
        length = struct.unpack(">H", body[index:index + 2])[0]
        index += 2
        value = body[index:index + length]
        index += length
        if key:
            attribute = key.decode("utf-8", "replace")
        if attribute not in wanted:
            continue
        if tag == 0x21 and len(value) == 4:
            decoded = struct.unpack(">i", value)[0]
        elif tag == 0x22:
            decoded = value[:1] == b"\x01"
        else:
            decoded = value.decode("utf-8", "replace")
        result.setdefault(attribute, []).append(decoded)
    return result


def _request(uri, operation, fields=(), data=b""):
    parsed = urlparse(uri)
    if parsed.scheme not in ("ipp", "ipps") or not parsed.hostname:
        raise SystemExit("anos-printer: нужен адрес ipp://…")
    scheme = "https" if parsed.scheme == "ipps" else "http"
    target = "%s://%s:%s%s" % (scheme, parsed.hostname, parsed.port or 631, parsed.path or "/")
    rid = int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF | 1
    request = urllib.request.Request(target, data=_message(operation, rid, uri, fields, data),
                                     method="POST", headers={"Content-Type": "application/ipp"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=20) as response:
            if not response.headers.get("Content-Type", "").startswith("application/ipp"):
                raise SystemExit("anos-printer: устройство не отвечает по IPP")
            return _parse(response.read(), rid)
    except urllib.error.URLError as error:
        raise SystemExit("anos-printer: принтер недоступен: %s" % error)


def printer_info(uri):
    fields = [(0x44, "requested-attributes" if i == 0 else "", name)
              for i, name in enumerate(["printer-name", "document-format-supported",
                                         "printer-is-accepting-jobs"])]
    reply = _request(uri, 0x000B, fields)
    name = (reply.get("printer-name") or [urlparse(uri).hostname or uri])[0]
    return {
        "uri": uri,
        "name": str(name)[:120],
        "pdf": "application/pdf" in reply.get("document-format-supported", []),
        "accepting": (reply.get("printer-is-accepting-jobs") or [False])[0] is True,
    }


def discover():
    try:
        result = subprocess.run(["/usr/bin/avahi-browse", "-rtp", "_ipp._tcp"],
                                capture_output=True, text=True, timeout=8)
        stdout = result.stdout
    except (OSError, subprocess.SubprocessError):
        return []
    printers = {}
    for row in stdout.splitlines():
        fields = row.split(";")
        if fields[0] != "=" or len(fields) < 9 or not fields[8].isdigit():
            continue
        address = fields[7]
        if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", address):
            continue
        found = re.search(r'"rp=([A-Za-z0-9._/-]+)"', ";".join(fields[9:]))
        if not found or ".." in found.group(1).split("/"):
            continue
        uri = "ipp://%s:%s/%s" % (address, fields[8], found.group(1).lstrip("/"))
        if len(printers) < 12:
            printers[uri] = {"uri": uri, "name": fields[3].replace("\\032", " ")[:100]}
    return list(printers.values())


def load():
    try:
        with open(CONFIG, "r", encoding="utf-8") as stream:
            data = json.load(stream)
        return data if isinstance(data, dict) and data.get("uri") else None
    except (OSError, ValueError):
        return None


def save(data):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    pending = CONFIG + ".tmp"
    with open(pending, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False)
    os.replace(pending, CONFIG)
    print("принтер настроен: %s — %s" % (data["name"], data["uri"]))


def cmd_set(uri, name=None):
    info = printer_info(uri)
    if not info["pdf"]:
        raise SystemExit("anos-printer: принтер не принимает application/pdf")
    if not info["accepting"]:
        raise SystemExit("anos-printer: принтер сейчас не принимает задания")
    save({"uri": uri, "name": name or info["name"], "updated": int(time.time())})
    return 0


def cmd_status():
    config = load()
    if not config:
        print("принтер не настроен (anos-printer set ipp://…)")
        return 1
    print(json.dumps(config, ensure_ascii=False))
    try:
        info = printer_info(config["uri"])
        print("доступен: name=%s accepting=%s pdf=%s"
              % (info["name"], info["accepting"], info["pdf"]))
    except SystemExit as error:
        print(str(error))
    return 0


def _send_job(data, name):
    config = load()
    if not config:
        raise SystemExit("anos-printer: принтер не настроен (anos-printer set …)")
    reply = _request(config["uri"], 0x0002, [
        (0x42, "requesting-user-name", "ANOS"),
        (0x42, "job-name", name),
        (0x49, "document-format", "application/pdf"),
    ], data)
    job = (reply.get("job-id") or [None])[0]
    print("задание принято%s" % (" № %s" % job if job is not None else ""))
    return 0


def cmd_print(path):
    if not os.path.isfile(path):
        raise SystemExit("anos-printer: нет файла %s" % path)
    with open(path, "rb") as stream:
        data = stream.read()
    if not data.startswith(b"%PDF"):
        raise SystemExit("anos-printer: ожидается PDF")
    return _send_job(data, os.path.basename(path))


TEST_PDF = b"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj
4 0 obj << /Length 44 >> stream
BT /F1 14 Tf 20 80 Td (ANOS Operator test page) Tj ET
endstream endobj
5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
trailer << /Root 1 0 R >>
%%EOF
"""


def cmd_test():
    with tempfile.NamedTemporaryFile(suffix=".pdf", prefix="anos-printer-test-", delete=False) as stream:
        stream.write(TEST_PDF)
        path = stream.name
    try:
        return cmd_print(path)
    finally:
        os.unlink(path)


def main(argv):
    parser = argparse.ArgumentParser(prog="anos-printer")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discover")
    p = sub.add_parser("set")
    p.add_argument("uri")
    p.add_argument("--name")
    sub.add_parser("status")
    sub.add_parser("test")
    p = sub.add_parser("print")
    p.add_argument("file")
    sub.add_parser("clear")
    args = parser.parse_args(argv[1:])
    if args.command == "discover":
        for row in discover():
            print("%s — %s" % (row["name"], row["uri"]))
        return 0
    if args.command == "set":
        return cmd_set(args.uri, args.name)
    if args.command == "status":
        return cmd_status()
    if args.command == "test":
        return cmd_test()
    if args.command == "print":
        return cmd_print(args.file)
    if args.command == "clear":
        try:
            os.unlink(CONFIG)
            print("настройка принтера удалена")
        except FileNotFoundError:
            pass
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
