#!/usr/bin/env python3
"""Минимальный WebDAV-сервер для стенда облачного конфигуратора ANOS.

Поддерживает PROPFIND (Depth 0/1), MKCOL, PUT, GET/HEAD, DELETE, OPTIONS.
Только лабораторный стенд: Basic-аутентификация, HTTPS с самоподписанным сертификатом.
"""
import argparse
import base64
import os
import posixpath
import shutil
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape


def _clean(path):
    path = posixpath.normpath(unquote(path))
    if path in ("", "/"):
        return "/"
    return "/" + path.lstrip("/")


class Handler(BaseHTTPRequestHandler):
    server_version = "ANOSCloudDAV/0.1"

    def log_message(self, fmt, *args):
        print("%s %s" % (self.address_string(), fmt % args), flush=True)

    def _authorized(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="anos-cloud"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        try:
            given = base64.b64decode(header[6:]).decode("utf-8")
        except Exception:
            given = ""
        expected = "%s:%s" % (self.server.user, self.server.password)
        if given != expected:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        return True

    def _fs(self, url_path):
        path = _clean(url_path)
        root = self.server.root
        fs = os.path.join(root, path.lstrip("/"))
        if os.path.commonpath([os.path.abspath(fs), os.path.abspath(root)]) != os.path.abspath(root):
            return None, path
        return fs, path

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("DAV", "1")
        self.send_header("Allow", "OPTIONS, PROPFIND, MKCOL, PUT, GET, HEAD, DELETE")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _propfind(self):
        fs, path = self._fs(urlsplit(self.path).path)
        if fs is None or not os.path.exists(fs):
            return self._simple(404, b"not found")
        depth = self.headers.get("Depth", "1").strip()
        entries = [(path.rstrip("/") + "/", fs)]
        if depth != "0" and os.path.isdir(fs):
            for name in sorted(os.listdir(fs)):
                child = posixpath.join(path.rstrip("/") + "/", name)
                entries.append((child, os.path.join(fs, name)))
        parts = []
        for href, full in entries:
            st = os.stat(full)
            is_dir = os.path.isdir(full)
            rtype = "<D:resourcetype><D:collection/></D:resourcetype>" if is_dir else "<D:resourcetype/>"
            size = "" if is_dir else "<D:getcontentlength>%d</D:getcontentlength>" % st.st_size
            parts.append(
                "<D:response><D:href>%s</D:href><D:propstat><D:prop>%s%s"
                "<D:getlastmodified>%s</D:getlastmodified></D:prop>"
                "<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>"
                % (escape(href), rtype, size, self.date_time_string(st.st_mtime))
            )
        body = ('<?xml version="1.0" encoding="utf-8"?>'
                '<D:multistatus xmlns:D="DAV:">' + "".join(parts) + "</D:multistatus>").encode("utf-8")
        self.send_response(207)
        self.send_header("Content-Type", "application/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PROPFIND(self):
        if not self._authorized():
            return
        self._propfind()

    def do_MKCOL(self):
        if not self._authorized():
            return
        fs, _ = self._fs(urlsplit(self.path).path)
        if fs is None:
            return self._simple(400, b"bad path")
        if os.path.exists(fs):
            return self._simple(405, b"exists")
        try:
            os.makedirs(fs)
        except OSError as error:
            return self._simple(409, str(error).encode())
        self._simple(201, b"")

    def do_PUT(self):
        if not self._authorized():
            return
        fs, _ = self._fs(urlsplit(self.path).path)
        if fs is None:
            return self._simple(400, b"bad path")
        length = int(self.headers.get("Content-Length", "0") or 0)
        data = self.rfile.read(length) if length else b""
        try:
            os.makedirs(os.path.dirname(fs), exist_ok=True)
            with open(fs, "wb") as stream:
                stream.write(data)
        except OSError as error:
            return self._simple(409, str(error).encode())
        self._simple(201, b"")

    def _send_file(self, fs, head=False):
        if not os.path.isfile(fs):
            return self._simple(404, b"not found")
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(os.path.getsize(fs)))
        self.end_headers()
        if not head:
            with open(fs, "rb") as stream:
                shutil.copyfileobj(stream, self.wfile)

    def do_GET(self):
        if not self._authorized():
            return
        fs, _ = self._fs(urlsplit(self.path).path)
        if fs is None:
            return self._simple(400, b"bad path")
        self._send_file(fs)

    def do_HEAD(self):
        if not self._authorized():
            return
        fs, _ = self._fs(urlsplit(self.path).path)
        if fs is None:
            return self._simple(400, b"bad path")
        self._send_file(fs, head=True)

    def do_DELETE(self):
        if not self._authorized():
            return
        fs, _ = self._fs(urlsplit(self.path).path)
        if fs is None or fs == self.server.root:
            return self._simple(400, b"bad path")
        if not os.path.exists(fs):
            return self._simple(404, b"not found")
        if os.path.isdir(fs) and not os.path.islink(fs):
            shutil.rmtree(fs)
        else:
            os.unlink(fs)
        self._simple(204, b"")

    def _simple(self, code, body):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=18443)
    parser.add_argument("--root", required=True)
    parser.add_argument("--user", default="ac23")
    parser.add_argument("--password", default="ac23pass")
    parser.add_argument("--cert")
    parser.add_argument("--key")
    args = parser.parse_args()
    os.makedirs(args.root, exist_ok=True)
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.root = os.path.abspath(args.root)
    httpd.user = args.user
    httpd.password = args.password
    if args.cert and args.key:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)
        httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    print("ANOS cloud DAV on %s:%s root=%s" % (args.host, args.port, httpd.root), flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
