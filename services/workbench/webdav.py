"""One user-selected WebDAV collection, with bounded transfers and no redirects."""

import base64
import hashlib
import http.client
from pathlib import PurePosixPath
import re
import time
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from uuid import uuid4
from xml.etree import ElementTree

MIB = 1024 * 1024
MAX_FILE = 16 * MIB
DAV = "{DAV:}"
KINDS = {".jpg": "photos", ".jpeg": "photos", ".mp4": "video", ".pdf": "pdf"}
TRASH = ".anos-trash"
TRASH_PAGE_SIZE = 6
TRASH_ID = re.compile(r"[0-9]{13}-[0-9a-f]{32}")


class WorkError(Exception):
    pass


def safe_name(name):
    return (
        isinstance(name, str) and 0 < len(name) <= 180 and name not in {".", ".."}
        and not any(ch in name for ch in "/\\")
        and all(ch.isprintable() for ch in name)
    )


def strong_etag(value):
    return isinstance(value, str) and len(value) <= 256 and re.fullmatch(r'"[!#-~]*"', value) is not None


class WebDAV:
    def __init__(self, profile):
        url = urlsplit(profile["url"])
        if (url.scheme not in {"https", "http"} or not url.hostname or url.username or url.password
                or url.fragment or url.query or "\\" in url.path):
            raise WorkError("Укажите чистый HTTPS-адрес папки WebDAV.")
        user, password = profile.get("user", ""), profile.get("password", "")
        if url.scheme == "http" and not (
            profile.get("fixture") is True and url.hostname == "127.0.0.1" and not user and not password
        ):
            raise WorkError("Для облака требуется HTTPS.")
        path = unquote(url.path, errors="strict")
        if ("\\" in path or any(segment in {".", ".."} for segment in path.split("/"))
                or any(ord(ch) < 32 for ch in path)):
            raise WorkError("Адрес папки WebDAV указан неверно.")
        self.url = url
        self.prefix = path.rstrip("/") + "/"
        self.headers = {}
        if user or password:
            token = base64.b64encode((user + ":" + password).encode()).decode("ascii")
            self.headers["Authorization"] = "Basic " + token

    def path(self, name=None, directory=()):
        if any(not safe_name(segment) for segment in directory) or (name is not None and not safe_name(name)):
            raise WorkError("Не удалось определить имя файла.")
        parent = self.prefix + "".join(segment + "/" for segment in directory)
        return quote(parent, safe="/") + (quote(name, safe="") if name else "")

    def request(self, method, name=None, *, directory=(), body=None, headers=None, status=(200,)):
        address = self.path(name, directory)
        kind = http.client.HTTPSConnection if self.url.scheme == "https" else http.client.HTTPConnection
        conn = kind(self.url.hostname, self.url.port, timeout=9)
        try:
            conn.request(method, address, body=body, headers={**self.headers, **(headers or {})})
            response = conn.getresponse()
            if response.status not in status:
                if response.status in (401, 403):
                    raise WorkError("Облако отказало в доступе. Проверьте логин и пароль приложения.")
                if response.status == 412:
                    if method == "MOVE":
                        raise WorkError("Версия файла изменилась или в папке назначения уже есть файл с таким именем.")
                    raise WorkError("Файл с таким именем уже существует.")
                raise WorkError(f"WebDAV вернул HTTP {response.status}.")
            if response.status == 404:
                return None
            data = response.read((MAX_FILE if method == "GET" else MIB) + 1)
            if len(data) > (MAX_FILE if method == "GET" else MIB):
                raise WorkError("Ответ облака превысил лимит.")
            return data
        finally:
            conn.close()

    def members(self, directory=(), missing_allowed=False):
        body = (b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/>'
                b'<d:getcontentlength/><d:getetag/></d:prop></d:propfind>')
        headers = {"Depth": "1", "Content-Type": "application/xml"}
        # A missing trash folder is normal before the first move.
        data = self.request("PROPFIND", directory=directory, body=body, headers=headers,
                            status=(207, 404) if missing_allowed else (207,))
        if data is None:
            return []
        text = data.decode("utf-8-sig")
        if "<!DOCTYPE" in text.upper() or "\x00" in text:
            raise WorkError("Неподдерживаемый ответ WebDAV.")
        root = ElementTree.fromstring(text)
        members = []
        seen = set()
        prefix = unquote(self.path(directory=directory))
        for row in root.findall(DAV + "response"):
            href = urlsplit(row.findtext(DAV + "href", ""))
            if (href.query or href.fragment or
                    (href.netloc and (href.scheme != self.url.scheme or href.netloc != self.url.netloc))):
                continue
            path = unquote(href.path)
            if not path.startswith(prefix):
                continue
            props = next((p.find(DAV + "prop") for p in row.findall(DAV + "propstat")
                          if " 200 " in p.findtext(DAV + "status", "")), None)
            if props is None:
                continue
            collection = props.find(DAV + "resourcetype/" + DAV + "collection") is not None
            name = path[len(prefix):]
            if collection:
                name = name.removesuffix("/")
            if not safe_name(name) or name in seen:
                continue
            raw_size = props.findtext(DAV + "getcontentlength", "")
            size = int(raw_size) if raw_size.isascii() and raw_size.isdecimal() and len(raw_size) <= 12 else None
            member = {"name": name, "bytes": size, "collection": collection}
            etag = props.findtext(DAV + "getetag", "")
            if strong_etag(etag):
                member["etag"] = etag
            members.append(member)
            seen.add(name)
        return members

    def entries(self):
        files = []
        for member in self.members():
            if not member.pop("collection"):
                name = member["name"]
                files.append({**member, "kind": KINDS.get(PurePosixPath(name).suffix.lower(), "")})
        return sorted(files, key=lambda row: row["name"].casefold())[:300]

    def get(self, name):
        return self.request("GET", name)

    def publish(self, name, data):
        self.request("PUT", name, body=data, status=(200, 201, 204, 412),
                     headers={"If-None-Match": "*", "Content-Type": "application/octet-stream"})
        if hashlib.sha256(self.get(name)).digest() != hashlib.sha256(data).digest():
            raise WorkError("Контрольная сумма файла в облаке не совпала. Результат оставлен на Верстаке.")

    def move(self, name, source, target, etag):
        if not strong_etag(etag):
            raise WorkError("WebDAV не сообщил версию файла. Обновите список или проверьте настройки облака.")
        destination = urlunsplit((self.url.scheme, self.url.netloc, self.path(name, target), "", ""))
        self.request("MOVE", name, directory=source, status=(201, 204),
                     headers={"Destination": destination, "Overwrite": "F", "If-Match": etag})

    def move_to_trash(self, files):
        if (not isinstance(files, list) or not 1 <= len(files) <= 8
                or any(not isinstance(file, dict) or not safe_name(file.get("name"))
                       or not strong_etag(file.get("etag")) for file in files)
                or len({file["name"] for file in files}) != len(files)):
            raise WorkError("Выберите до восьми файлов с известной версией.")
        self.request("MKCOL", directory=(TRASH,), status=(201, 405))
        moved = []
        failure = None
        for file in files:
            entry = f"{time.time_ns() // 1_000_000:013}-{uuid4().hex}"
            directory = (TRASH, entry)
            try:
                self.request("MKCOL", directory=directory, status=(201,))
                self.move(file["name"], (), directory, file["etag"])
            except WorkError as error:
                failure = str(error)
                break
            except (OSError, http.client.HTTPException):
                failure = "WebDAV не подтвердил перемещение. Обновите список файлов и корзину."
                break
            moved.append(file["name"])
        return {"moved": moved, "failure": failure}

    def trash_page(self, offset):
        if type(offset) is not int or offset < 0 or offset % TRASH_PAGE_SIZE:
            raise WorkError("Страница корзины неизвестна.")
        directories = sorted(
            (row["name"] for row in self.members((TRASH,), missing_allowed=True)
             if row["collection"] and TRASH_ID.fullmatch(row["name"])), reverse=True)
        last_page = max(0, (len(directories) - 1) // TRASH_PAGE_SIZE * TRASH_PAGE_SIZE)
        offset = min(offset, last_page)
        files = []
        for entry in directories[offset:offset + TRASH_PAGE_SIZE]:
            rows = self.members((TRASH, entry), missing_allowed=True)
            if len(rows) == 1 and not rows[0]["collection"]:
                row = rows[0]
                files.append({"id": entry, "name": row["name"], "etag": row.get("etag"),
                              "movedAt": int(entry.split("-", 1)[0])})
        return {"files": files, "previous": offset - TRASH_PAGE_SIZE if offset else None,
                "next": offset + TRASH_PAGE_SIZE if offset < last_page else None}

    def restore_from_trash(self, entry, name, etag):
        if not isinstance(entry, str) or not TRASH_ID.fullmatch(entry):
            raise WorkError("Файл в корзине недоступен.")
        self.move(name, (TRASH, entry), (), etag)
