#!/usr/bin/env python3
"""Ранний экран сети: рисует статус сети на framebuffer Intel i915 до первого
кадра оболочки (cage/Electron).

- Ждёт появления i915-fb (на Optimus-ноутбуке nouveau может быть fb0).
- Показывает «Нет сети» / «Сеть подключена» по /sys/class/net/*/operstate.
- Выходит при первом кадре оболочки, при ошибке fb или через 90 с.
Не пишет в журнал секретов и не трогает Сейф.
"""
import fcntl
import mmap
import os
import struct
import sys
import time

FBIOGET_VSCREENINFO = 0x4600
SPLASH_DIR = "/opt/anos/splash"
BG = bytes((23, 17, 13, 255))  # BGRA
START = time.monotonic()


def load_bmp(path):
    data = open(path, "rb").read()
    if data[:2] != b"BM":
        raise ValueError("not a BMP")
    offset = struct.unpack_from("<I", data, 10)[0]
    width, height = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    if bpp != 32:
        raise ValueError("unsupported bpp %d" % bpp)
    row_bytes = width * 4
    if height > 0:  # bottom-up BMP
        rows = [data[offset + i * row_bytes: offset + (i + 1) * row_bytes]
                for i in range(height)]
        pixels = b"".join(reversed(rows))
    else:
        height = -height
        pixels = data[offset: offset + row_bytes * height]
    return width, height, pixels


def i915_fb():
    try:
        names = sorted(os.listdir("/sys/class/graphics"))
    except OSError:
        return None
    for n in names:
        if not n.startswith("fb") or not n[2:].isdigit():
            continue
        try:
            name = open("/sys/class/graphics/%s/name" % n).read().strip()
        except OSError:
            continue
        if name.startswith("i915"):
            return "/dev/" + n
    return None


def network_up():
    try:
        names = os.listdir("/sys/class/net")
    except OSError:
        return False
    for name in names:
        try:
            state = open("/sys/class/net/%s/operstate" % name).read().strip()
        except OSError:
            continue
        if state == "up":
            return True
    return False


def shell_frame_ready():
    return (os.path.exists("/run/anos-kiosk/vault-network-paint.json")
            or os.path.exists("/run/anos-kiosk/ui-ready.json")
            or os.path.exists("/run/anos-kiosk/chat-ready.json"))


def boot_seconds():
    try:
        return float(open("/proc/uptime").read().split()[0])
    except (OSError, ValueError, IndexError):
        return float("nan")


def log(message):
    print("anos-net-splash: " + message, flush=True)


def paint(mm, stride, fb_w, fb_h, bmp_path):
    width, height, pixels = load_bmp(bmp_path)
    w = min(width, fb_w)
    h = min(height, fb_h)
    ox = max(0, (fb_w - width) // 2)
    oy = max(0, (fb_h - height) // 2)
    row_bg = BG * fb_w
    for y in range(fb_h):
        mm[y * stride: y * stride + fb_w * 4] = row_bg
    src_row = width * 4
    for y in range(h):
        src = pixels[y * src_row: (y + 1) * src_row]
        start = (oy + y) * stride + ox * 4
        mm[start: start + w * 4] = src[:w * 4]


def main():
    deadline = START + 15
    dev = None
    while time.monotonic() < deadline:
        dev = i915_fb()
        if dev:
            break
        time.sleep(0.1)
    if not dev:
        return 0
    try:
        fb = open(dev, "r+b", buffering=0)
    except OSError:
        return 0
    try:
        var = fcntl.ioctl(fb.fileno(), FBIOGET_VSCREENINFO, b"\0" * 160)
        xres = struct.unpack_from("<I", var, 0)[0]
        yres = struct.unpack_from("<I", var, 4)[0]
        xvirt = struct.unpack_from("<I", var, 8)[0]
        yvirt = struct.unpack_from("<I", var, 12)[0]
        bpp = struct.unpack_from("<I", var, 24)[0]
        if bpp != 32 or xres == 0 or yres == 0:
            return 0
        stride = xvirt * 4
        size = stride * yvirt
        mm = mmap.mmap(fb.fileno(), size, mmap.MAP_SHARED,
                       mmap.PROT_READ | mmap.PROT_WRITE)
        shown = None
        reason = "timeout"
        try:
            while time.monotonic() - START < 90:
                up = network_up()
                current = os.path.join(
                    SPLASH_DIR,
                    "splash-connected.bmp" if up else "splash-none.bmp")
                if current != shown:
                    paint(mm, stride, xres, yres, current)
                    if shown is None:
                        log("first paint boot=%.2fs net=%s" % (boot_seconds(), up))
                    else:
                        log("status change boot=%.2fs net=%s" % (boot_seconds(), up))
                    shown = current
                if shell_frame_ready():
                    reason = "shell-frame"
                    break
                time.sleep(0.5)
        except OSError:
            reason = "fb-taken"  # fb забран оболочкой (cage/DRM) — экран ушёл
        finally:
            log("exit boot=%.2fs reason=%s" % (boot_seconds(), reason))
            mm.close()
    except Exception:
        pass
    finally:
        fb.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
