#!/usr/bin/env python3
"""Лабораторный IPP-принтер для стенда ANOS (без драйверов).

Принимает Get-Printer-Attributes (0x000B) и Print-Job (0x0002),
сохраняет принятый документ в --jobs (по умолчанию lab/ipp-jobs).
"""
import argparse
import os
import struct
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def attr(tag, name, value):
    if isinstance(value, str):
        value = value.encode("utf-8")
    name = name.encode("utf-8")
    return struct.pack(">BH", tag, len(name)) + name + struct.pack(">H", len(value)) + value


def parse_request(body):
    if len(body) < 8:
        raise ValueError("short IPP body")
    op = struct.unpack(">H", body[2:4])[0]
    rid = struct.unpack(">I", body[4:8])[0]
    index = 8
    attrs = {}
    name = ""
    while index < len(body):
        tag = body[index]
        index += 1
        if tag == 3:
            break
        if tag < 0x10:
            name = ""
            continue
        if index + 2 > len(body):
            break
        length = struct.unpack(">H", body[index:index + 2])[0]
        index += 2
        value = body[index:index + length]
        index += length
        if index + 2 > len(body):
            break
        length = struct.unpack(">H", body[index:index + 2])[0]
        index += 2
        payload = body[index:index + length]
        index += length
        if value:
            name = value.decode("utf-8", "replace")
        attrs.setdefault(name, []).append((tag, payload))
    return op, rid, attrs, body[index:]


class Handler(BaseHTTPRequestHandler):
    server_version = "ANOS-IPP-Sim/0.1"

    def log_message(self, fmt, *args):
        print("ipp-sim: " + fmt % args, flush=True)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length)
        try:
            op, rid, attrs, document = parse_request(body)
        except Exception as error:
            print("ipp-sim: bad request: %s" % error, flush=True)
            self.send_error(400)
            return
        uri = self.server.printer_uri
        reply = bytearray(struct.pack(">BBHI", 1, 1, 0, rid))
        reply += b"\x01"
        reply += attr(0x47, "attributes-charset", "utf-8")
        reply += attr(0x48, "attributes-natural-language", "ru")
        reply += attr(0x45, "printer-uri", uri)
        if op == 0x000B:  # Get-Printer-Attributes
            reply += b"\x04"
            reply += attr(0x42, "printer-name", self.server.printer_name)
            reply += attr(0x22, "printer-is-accepting-jobs", b"\x01")
            reply += attr(0x44, "document-format-supported", "application/pdf")
            reply += attr(0x44, "document-format-supported", "application/postscript")
            reply += b"\x03"
            print("ipp-sim: Get-Printer-Attributes → %s (%d bytes)" % (self.server.printer_name, length),
                  flush=True)
        elif op == 0x0002:  # Print-Job
            self.server.job_id += 1
            job = self.server.job_id
            name = (attrs.get("job-name", [(0, b"")])[0][1] or b"job").decode("utf-8", "replace")
            ext = ".pdf" if attrs.get("document-format", [(0, b"application/pdf")])[0][1].lower().endswith(b"pdf") else ".bin"
            path = os.path.join(self.server.jobs_dir, "job-%04d-%s%s" % (job, name[:60].replace("/", "_"), ext))
            with open(path, "wb") as stream:
                stream.write(document)
            print("ipp-sim: Print-Job #%d %r bytes=%d → %s" % (job, name, len(document), path), flush=True)
            reply += b"\x04"
            reply += attr(0x21, "job-id", struct.pack(">i", job))
            reply += attr(0x45, "job-uri", "%s/jobs/%d" % (uri.rstrip("/"), job))
            reply += b"\x03"
        else:
            # unsupported operation: 0x0501 operation-not-supported
            reply = bytearray(struct.pack(">BBHI", 1, 1, 0x0501, rid))
            reply += b"\x03"
        self.send_response(200)
        self.send_header("Content-Type", "application/ipp")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8631)
    parser.add_argument("--jobs", default="lab/ipp-jobs")
    parser.add_argument("--name", default="ANOS Virtual Printer")
    args = parser.parse_args()
    os.makedirs(args.jobs, exist_ok=True)
    httpd = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    httpd.jobs_dir = os.path.abspath(args.jobs)
    httpd.job_id = 41
    httpd.printer_name = args.name
    httpd.printer_uri = "ipp://192.168.50.138:%d/ipp/print" % args.port
    print("ANOS IPP simulator on %s" % httpd.printer_uri, flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
