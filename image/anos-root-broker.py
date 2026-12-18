#!/usr/bin/python3
"""ANOS root operator broker.

Слушает локальный Unix-сокет и выполняет команды /bin/sh -c от имени root.
Доступ разрешён только uid 0 и пользователю anos-kiosk (проверка SO_PEERCRED).

Протокол: одна строка JSON на запрос.
  {"cmd": "...", "cwd": "/", "timeout": 600}
Ответ: одна строка JSON.
  {"rc": 0, "stdout": "...", "stderr": "...", "truncated": false}
"""

import json
import os
import pwd
import signal
import socket
import socketserver
import struct
import subprocess
import sys

SOCKET_PATH = os.environ.get("ANOS_ROOT_OPERATOR_SOCKET", "/run/anos-root-operator.sock")
MAX_REQUEST = 4 * 1024 * 1024
MAX_OUTPUT = 200 * 1024
DEFAULT_TIMEOUT = 600
MAX_TIMEOUT = 3600


def allowed_uids():
    uids = {0}
    try:
        uids.add(pwd.getpwnam("anos-kiosk").pw_uid)
    except KeyError:
        pass
    return uids


ALLOWED_UIDS = allowed_uids()


def clip(data):
    if len(data) <= MAX_OUTPUT:
        return data, False
    half = MAX_OUTPUT // 2
    return data[:half] + b"\n... [output clipped] ...\n" + data[-half:], True


class Handler(socketserver.StreamRequestHandler):
    def reply(self, payload):
        try:
            self.wfile.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            self.wfile.flush()
        except OSError:
            pass

    def fail(self, rc, message):
        self.reply({"rc": rc, "stdout": "", "stderr": message + "\n", "truncated": False})

    def handle(self):
        try:
            raw = self.request.getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
            )
            pid, uid, gid = struct.unpack("3i", raw)
        except OSError as exc:
            self.fail(126, "anos-root: cannot verify peer: %s" % exc)
            return
        if uid not in ALLOWED_UIDS:
            print("[anos-root] denied uid=%s pid=%s" % (uid, pid), flush=True)
            self.fail(126, "anos-root: access denied")
            return
        self.request.settimeout(None)
        try:
            line = self.rfile.readline(MAX_REQUEST)
        except OSError as exc:
            self.fail(125, "anos-root: read failed: %s" % exc)
            return
        if not line:
            return
        try:
            request = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            self.fail(2, "anos-root: bad request: %s" % exc)
            return
        if not isinstance(request, dict):
            self.fail(2, "anos-root: bad request")
            return
        cmd = request.get("cmd", "")
        if not isinstance(cmd, str) or not cmd.strip():
            self.reply({"rc": 0, "stdout": "pong uid=%s\n" % os.getuid(), "stderr": "", "truncated": False})
            return
        try:
            timeout = int(request.get("timeout") or DEFAULT_TIMEOUT)
        except (TypeError, ValueError):
            timeout = DEFAULT_TIMEOUT
        timeout = max(1, min(timeout, MAX_TIMEOUT))
        cwd = request.get("cwd") or "/"
        if not isinstance(cwd, str) or not os.path.isdir(cwd):
            self.fail(2, "anos-root: no such directory: %s" % cwd)
            return
        print("[anos-root] uid=%s pid=%s cmd=%r" % (uid, pid, cmd[:1000]), flush=True)
        env = dict(os.environ)
        env["PATH"] = env.get("PATH") or "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
        env.setdefault("LANG", "C.UTF-8")
        try:
            proc = subprocess.Popen(
                ["/bin/sh", "-c", cmd],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
                env=env,
                start_new_session=True,
            )
        except OSError as exc:
            self.fail(126, "anos-root: cannot start command: %s" % exc)
            return
        try:
            out, err = proc.communicate(timeout=timeout)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            out, err = proc.communicate()
            rc = 124
            err = (err or b"") + ("\nanos-root: timeout after %ss\n" % timeout).encode()
        out, out_clipped = clip(out or b"")
        err, err_clipped = clip(err or b"")
        self.reply(
            {
                "rc": 0 if rc is None else rc,
                "stdout": out.decode("utf-8", "replace"),
                "stderr": err.decode("utf-8", "replace"),
                "truncated": bool(out_clipped or err_clipped),
            }
        )


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    try:
        os.unlink(SOCKET_PATH)
    except FileNotFoundError:
        pass
    server = Server(SOCKET_PATH, Handler)
    try:
        kiosk = pwd.getpwnam("anos-kiosk")
        os.chown(SOCKET_PATH, 0, kiosk.pw_gid)
        os.chmod(SOCKET_PATH, 0o660)
    except KeyError:
        os.chmod(SOCKET_PATH, 0o600)
    print("[anos-root] listening on %s" % SOCKET_PATH, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        try:
            os.unlink(SOCKET_PATH)
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    main()
