#!/usr/bin/env python3
"""Генератор BMP для раннего экрана сети (запуск на Mac при сборке).

Пишет image/out/splash-none.bmp и image/out/splash-connected.bmp:
1366x768, 32 bpp BI_RGB, BGRA (порядок байт framebuffer), строки снизу вверх.
Требует Pillow: python3 -m pip install pillow (или окружение DSH).
"""
import struct
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("Нужен Pillow: python3 -m pip install pillow")

WIDTH, HEIGHT = 1920, 1080
BG = (13, 17, 23, 255)
FG = (238, 242, 246, 255)
DIM = (148, 163, 184, 255)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/SFNS.ttf",
]


def font(size):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def render(status_line, out_path):
    img = Image.new("RGBA", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    title = font(140)
    subtitle = font(42)
    status = font(80)
    hint = font(30)

    def center(text, f, y, color):
        box = draw.textbbox((0, 0), text, font=f)
        draw.text(((WIDTH - (box[2] - box[0])) / 2, y), text, font=f, fill=color)

    center("ANOS", title, 300, FG)
    center("AI Terminal OS", subtitle, 470, DIM)
    center(status_line, status, 560, FG)
    center("Экран PIN и настройки Wi-Fi появятся через несколько секунд",
           hint, HEIGHT - 100, DIM)

    raw = bytearray()
    for r, g, b, a in img.getdata():
        raw += bytes((b, g, r, a))  # BGRA
    rows = [bytes(raw[y * WIDTH * 4:(y + 1) * WIDTH * 4])
            for y in reversed(range(HEIGHT))]  # BMP: снизу вверх
    pixels = b"".join(rows)

    header = struct.pack(
        "<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack(
        "<IiiHHIIiiII", 40, WIDTH, HEIGHT, 1, 32, 0, len(pixels),
        2835, 2835, 0, 0)
    Path(out_path).write_bytes(header + info + pixels)
    print("написан", out_path, len(pixels) // 1024, "КиБ")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "out"
    out.mkdir(exist_ok=True)
    render("Нет сети", out / "splash-none.bmp")
    render("Сеть подключена", out / "splash-connected.bmp")
