"""Нарисовать иконки кнопок плагина (PNG 24 и 48 px) без сторонних библиотек."""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "plugin" / "icons"
GREEN, COPPER, WHITE = (13, 74, 53), (212, 128, 42), (244, 247, 242)


def png(path, size, pixel):
    rows = b"".join(b"\x00" + b"".join(bytes(pixel(x, y, size)) for x in range(size)) for y in range(size))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    path.write_bytes(data)


def disc(x, y, s, color, inner):
    c = (s - 1) / 2
    r = math.hypot(x - c, y - c) / (s / 2)
    if r > 0.97:
        return (0, 0, 0, 0)
    return (*inner(x / s, y / s, color), 255)


def seg_d(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def check_icon(u, v, c):
    d = min(seg_d(u, v, .25, .52, .43, .7), seg_d(u, v, .43, .7, .76, .32))
    return WHITE if d < .08 else c


def hint_icon(u, v, c):
    ring = abs(math.hypot(u - .5, v - .42) - .2) < .065 and v < .55
    stem = abs(u - .5) < .065 and .5 < v < .66
    dot = math.hypot(u - .5, v - .79) < .075
    return WHITE if ring or stem or dot else c


def next_icon(u, v, c):
    d = min(seg_d(u, v, .25, .5, .72, .5), seg_d(u, v, .52, .3, .74, .5), seg_d(u, v, .52, .7, .74, .5))
    return WHITE if d < .075 else c


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn, col in (("check", check_icon, GREEN), ("hint", hint_icon, COPPER), ("next", next_icon, GREEN)):
        for s in (24, 48):
            png(OUT / f"{name}-{s}.png", s, lambda x, y, size, fn=fn, col=col: disc(x, y, size, col, fn))
    print("icons ->", OUT)


if __name__ == "__main__":
    main()
