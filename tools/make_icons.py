"""Иконки кнопок плагина в стиле KiCad 10 (PNG 24/48 px, светлая и тёмная темы).

Без сторонних библиотек: фигуры заданы функциями расстояния (SDF), сглаживание —
суперсэмплинг 4×4. Стиль как у штатных иконок KiCad: тонкий контур платы в цвете
интерфейса + цветной значок действия.

  python tools/make_icons.py   →   plugin/icons/{check,hint,next,task,reset}-{24,48}[-dark].png
"""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "plugin" / "icons"
INK = {"light": (74, 74, 74), "dark": (208, 208, 208)}
GREEN, AMBER, BLUE, WHITE = (46, 164, 79), (232, 163, 23), (47, 128, 237), (255, 255, 255)
SS = 4  # суперсэмплинг


# --- примитивы (координаты в долях 0..1) ---------------------------------------

def d_seg(x, y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - ax - t * dx, y - ay - t * dy)


def d_rrect(x, y, x0, y0, x1, y1, r):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = abs(x - cx) - hx, abs(y - cy) - hy
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r


def stroke(d, w):
    return abs(d) <= w / 2


# --- слои иконок: список (условие(x,y) -> bool, цвет) сверху вниз = порядок рисования

def board(ink, w):
    """Контур платы с двумя площадками — общая подложка всех кнопок."""
    return [
        (lambda x, y: stroke(d_rrect(x, y, .08, .14, .74, .74, .07), w), ink),
        (lambda x, y: math.hypot(x - .25, y - .33) < .055, ink),
        (lambda x, y: math.hypot(x - .45, y - .33) < .055, ink),
        (lambda x, y: stroke(d_seg(x, y, .25, .33, .25, .55), w * .8), ink),
    ]


def badge(color):
    return [(lambda x, y: math.hypot(x - .70, y - .70) < .29, (255, 255, 255, 0)),  # «вырез» вокруг значка
            (lambda x, y: math.hypot(x - .70, y - .70) < .25, color)]


def icon_check(ink, w):
    return board(ink, w) + badge(GREEN) + [
        (lambda x, y: min(d_seg(x, y, .59, .71, .67, .79), d_seg(x, y, .67, .79, .82, .62)) < w * .7, WHITE)]


def icon_next(ink, w):
    return board(ink, w) + badge(BLUE) + [
        (lambda x, y: min(d_seg(x, y, .59, .70, .81, .70), d_seg(x, y, .73, .61, .82, .70),
                          d_seg(x, y, .73, .79, .82, .70)) < w * .7, WHITE)]


def icon_reset(ink, w):
    """Плата и круговая стрелка: начать заново."""
    def arc(x, y):
        dx, dy = x - .70, y - .70
        a = math.degrees(math.atan2(-dy, dx)) % 360
        return abs(math.hypot(dx, dy) - .125) < w * .55 and not 20 < a < 80
    head = lambda x, y: .74 < x < .87 and y > .50 and abs(x - .805) < (.685 - y) * .55 and y < .685
    return board(ink, w) + badge((214, 108, 31)) + [(arc, WHITE), (head, WHITE)]


def icon_task(ink, w):
    """Лист с условием: контур, строки, отметка пункта."""
    sheet = [(lambda x, y: stroke(d_rrect(x, y, .18, .08, .82, .92, .07), w), ink)]
    lines = [(lambda x, y, yy=yy: d_seg(x, y, .46, yy, .68, yy) < w * .5, ink) for yy in (.30, .50, .70)]
    dots = [(lambda x, y, yy=yy: math.hypot(x - .32, y - yy) < .055, BLUE) for yy in (.30, .50, .70)]
    return sheet + lines + dots


def icon_hint(ink, w):
    # лампочка: колба (окружность), цоколь с резьбой, нить накала
    cx, cy, r = .5, .37, .31
    return [
        (lambda x, y: math.hypot(x - cx, y - cy) < r, AMBER),
        (lambda x, y: stroke(math.hypot(x - cx, y - cy) - r, w), ink),
        (lambda x, y: abs(x - .5) < .14 and .64 < y < .86, ink),
        (lambda x, y: abs(x - .5) < .10 and .69 < y < .82 and (int(y * 30) % 2 == 0), (255, 255, 255, 0)),
        (lambda x, y: abs(x - .5) < .07 and .86 <= y < .94, ink),
        (lambda x, y: min(d_seg(x, y, .5, .25, .5, .45), d_seg(x, y, .5, .45, .42, .53),
                          d_seg(x, y, .5, .45, .58, .53)) < w * .5, (110, 70, 0)),
    ]


def render(layers, size):
    px = []
    for j in range(size):
        row = []
        for i in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sj in range(SS):
                for si in range(SS):
                    x = (i + (si + .5) / SS) / size
                    y = (j + (sj + .5) / SS) / size
                    col = None
                    for cond, c in layers:
                        if cond(x, y):
                            col = c
                    if col is not None and (len(col) == 3 or col[3] > 0):
                        acc[0] += col[0]
                        acc[1] += col[1]
                        acc[2] += col[2]
                        acc[3] += 1
            n = SS * SS
            a = acc[3] / n
            if acc[3]:
                row.append((int(acc[0] / acc[3]), int(acc[1] / acc[3]), int(acc[2] / acc[3]), int(round(a * 255))))
            else:
                row.append((0, 0, 0, 0))
        px.append(row)
    return px


def write_png(path, px):
    h, w = len(px), len(px[0])
    raw = b"".join(b"\x00" + b"".join(bytes(p) for p in row) for row in px)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    for name, fn in (("check", icon_check), ("hint", icon_hint), ("next", icon_next), ("task", icon_task), ("reset", icon_reset)):
        for theme, ink in INK.items():
            for size in (24, 48):
                w = 1.7 / size * (24 / 24) if size == 24 else 2.6 / size
                suffix = "" if theme == "light" else "-dark"
                write_png(OUT / f"{name}-{size}{suffix}.png", render(fn(ink, w), size))
    print("icons ->", OUT)


if __name__ == "__main__":
    main()
