"""Мини-библиотека для рисунков курса в формате SVG (вместо псевдографики).

Зачем: псевдографика (рамки из символов │ ┌ ► ░) ровна, только если у всех символов
одинаковая ширина. Шрифт браузера содержит не все такие символы, недостающие берутся из
другого шрифта с другой шириной, и линии «съезжают». Рисунок SVG состоит из линий и
надписей с координатами, поэтому выглядит одинаково в любом браузере.

Цвета задаются классами k-* через переменные страницы (var(--ink) и др.): рисунок,
встроенный в страницу курса, следует светлой и тёмной теме. В отдельном файле .svg
переменных нет, и действуют запасные цвета светлой темы.

Рисунки не используют id (маркеры стрелок, узоры): в одной странице их много, и
одинаковые id мешали бы друг другу. Наконечники стрелок рисуются многоугольниками.
"""
import html
import math

CSS = (
    ".k-l{fill:none;stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}"
    ".k-th{fill:none;stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1.1;stroke-linecap:round}"
    ".k-d{fill:none;stroke:#4d5e56;stroke:var(--mut,#4d5e56);stroke-width:1.3;stroke-dasharray:5 4}"
    ".k-f{fill:#14211b;fill:var(--ink,#14211b)}"
    ".k-b{fill:#f2f6f3;fill:var(--panel,#f2f6f3);stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1.4}"
    ".k-bw{fill:#fff;fill:var(--bg,#fff);stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1.4}"
    ".k-bd{fill:none;stroke:#4d5e56;stroke:var(--mut,#4d5e56);stroke-width:1.3;stroke-dasharray:5 4}"
    ".k-t{fill:#14211b;fill:var(--ink,#14211b);font:13px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-tb{fill:#14211b;fill:var(--ink,#14211b);font:600 13px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-ts{fill:#4d5e56;fill:var(--mut,#4d5e56);font:11.5px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-tp{fill:#4d5e56;fill:var(--mut,#4d5e56);font:10.5px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-cu{fill:none;stroke:#c8741f;stroke:var(--cu,#d4802a);stroke-width:6;stroke-linecap:round;stroke-linejoin:round}"
    ".k-cut{fill:none;stroke:#c8741f;stroke:var(--cu,#d4802a);stroke-width:2.4;stroke-linecap:round;stroke-linejoin:round}"
    ".k-fcu{fill:#c8741f;fill:var(--cu,#d4802a)}"
    ".k-gp{fill:#cfe3d6;fill:light-dark(#cfe3d6,#1c3b2d);stroke:#7fa891;stroke:light-dark(#7fa891,#3d6b55);stroke-width:1}"
    ".k-slot{fill:#fff;fill:var(--bg,#fff);stroke:#7fa891;stroke:light-dark(#7fa891,#3d6b55);stroke-width:1}"
    ".k-ok{fill:none;stroke:#1d7a3e;stroke:light-dark(#1d7a3e,#5fd08a);stroke-width:2;stroke-dasharray:6 4;stroke-linecap:round}"
    ".k-bad{fill:none;stroke:#b3261e;stroke:light-dark(#b3261e,#ff8a80);stroke-width:2;stroke-dasharray:6 4;stroke-linecap:round}"
    ".k-okf{fill:#1d7a3e;fill:light-dark(#1d7a3e,#5fd08a)}"
    ".k-badf{fill:#b3261e;fill:light-dark(#b3261e,#ff8a80)}"
    ".k-okt{fill:#1d7a3e;fill:light-dark(#1d7a3e,#5fd08a);font:600 13px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-badt{fill:#b3261e;fill:light-dark(#b3261e,#ff8a80);font:600 13px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-lbad{fill:#b3261e;fill:light-dark(#b3261e,#ff8a80);fill-opacity:.16;stroke:none}"
    ".k-lok{fill:#1d7a3e;fill:light-dark(#1d7a3e,#5fd08a);fill-opacity:.16;stroke:none}"
    ".k-za{fill:#dce9f7;fill:light-dark(#dce9f7,#172a3d);stroke:#6f93b8;stroke:light-dark(#6f93b8,#41617f);stroke-width:1}"
    ".k-zd{fill:#f6edd5;fill:light-dark(#f6edd5,#36301b);stroke:#b59a55;stroke:light-dark(#b59a55,#7a6a3a);stroke-width:1}"
    ".k-pcb{fill:#2f6b4f;fill:light-dark(#2f6b4f,#1f4a37);stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1.4}"
    ".k-silk{fill:none;stroke:#f4f7f2;stroke-width:1.5;stroke-linejoin:round}"
    ".k-silkt{fill:#f4f7f2;font:12px 'Fira Sans','Segoe UI',system-ui,sans-serif}"
    ".k-pad{fill:#d9a05b;stroke:none}"
    ".k-hole{fill:#fff;fill:var(--bg,#fff);stroke:#d9a05b;stroke-width:2}"
    ".k-lsilk{fill:#f4f7f2;stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1}"
    ".k-lmask{fill:#2f6b4f;stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1}"
    ".k-lcu{fill:#d4802a;stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1}"
    ".k-lfr4{fill:#d8c58c;fill:light-dark(#d8c58c,#7a6a3e);stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1}"
    ".k-lpp{fill:#e8dcb5;fill:light-dark(#e8dcb5,#5c5236);stroke:#14211b;stroke:var(--ink,#14211b);stroke-width:1}"
)

CHAR_W = 7.1    # средняя ширина знака шрифта 13 px (кириллица) — для проверки, влезает ли надпись


def esc(s):
    return html.escape(str(s), quote=False)


def tw(s, size=13):
    """Примерная ширина надписи в пикселях."""
    return max(len(line) for line in str(s).split("\n")) * CHAR_W * size / 13


class Pic:
    def __init__(self, w, h, label):
        self.w, self.h, self.label = w, h, label
        self.e = []
        self.warn = []

    # --- основа -----------------------------------------------------------------------
    def raw(self, s):
        self.e.append(s)

    def line(self, *pts, cls="k-l"):
        p = " ".join(f"{x:g},{y:g}" for x, y in pts)
        self.raw(f'<polyline class="{cls}" points="{p}"/>')

    def path(self, d, cls="k-l"):
        self.raw(f'<path class="{cls}" d="{d}"/>')

    def head(self, x1, y1, x2, y2, cls="k-f", size=9):
        """Наконечник стрелки в точке (x2, y2), направленный от (x1, y1)."""
        a = math.atan2(y2 - y1, x2 - x1)
        w = size * 0.45
        bx, by = x2 - size * math.cos(a), y2 - size * math.sin(a)
        p1 = (bx + w * math.sin(a), by - w * math.cos(a))
        p2 = (bx - w * math.sin(a), by + w * math.cos(a))
        self.raw(f'<polygon class="{cls}" points="{x2:g},{y2:g} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"/>')

    def arrow(self, *pts, cls="k-l", hcls=None, both=False, size=9):
        """Ломаная со стрелкой на конце (both — на обоих концах). Линия укорачивается под наконечник."""
        hcls = hcls or {"k-l": "k-f", "k-th": "k-f", "k-cu": "k-fcu", "k-cut": "k-fcu", "k-ok": "k-okf",
                        "k-bad": "k-badf", "k-d": "k-f"}[cls]
        pts = list(pts)

        def cut(a, b):
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
            k = (size * 0.7) / d
            return (b[0] - (b[0] - a[0]) * k, b[1] - (b[1] - a[1]) * k)
        end, start = pts[-1], pts[0]
        body = pts[:]
        body[-1] = cut(pts[-2], pts[-1])
        if both:
            body[0] = cut(pts[1], pts[0])
        self.line(*body, cls=cls)
        self.head(*pts[-2], *end, cls=hcls, size=size)
        if both:
            self.head(*pts[1], *start, cls=hcls, size=size)

    def text(self, x, y, s, a="start", cls="k-t", lh=16):
        lines = str(s).split("\n")
        anchor = {"start": "start", "middle": "middle", "end": "end", "s": "start", "m": "middle", "e": "end"}[a]
        if len(lines) == 1:
            self.raw(f'<text class="{cls}" x="{x:g}" y="{y:g}" text-anchor="{anchor}">{esc(s)}</text>')
            return
        sp = "".join(f'<tspan x="{x:g}" dy="{0 if i == 0 else lh}">{esc(t)}</tspan>' for i, t in enumerate(lines))
        self.raw(f'<text class="{cls}" x="{x:g}" y="{y:g}" text-anchor="{anchor}">{sp}</text>')

    def rect(self, x, y, w, h, cls="k-b", rx=4):
        self.raw(f'<rect class="{cls}" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:g}"/>')

    def box(self, x, y, w, h, s, cls="k-b", tcls="k-t", rx=5, lh=16, title=None):
        """Прямоугольник с надписью по центру (строки через \\n); title — жирная первая строка."""
        self.rect(x, y, w, h, cls, rx)
        lines = ([title] if title else []) + (str(s).split("\n") if s else [])
        n = len(lines)
        y0 = y + h / 2 - (n - 1) * lh / 2 + 4.5
        for i, t in enumerate(lines):
            c = "k-tb" if (title and i == 0) else tcls
            self.text(x + w / 2, y0 + i * lh, t, "m", c)
            if tw(t, {"k-ts": 11.5, "k-tp": 10.5}.get(c, 13)) > w - 6:
                self.warn.append(f"надпись шире рамки ({tw(t):.0f} > {w}): {t}")

    def dot(self, x, y, r=3.2, cls="k-f"):
        self.raw(f'<circle class="{cls}" cx="{x:g}" cy="{y:g}" r="{r:g}"/>')

    def circle(self, x, y, r, cls="k-l"):
        self.raw(f'<circle class="{cls}" cx="{x:g}" cy="{y:g}" r="{r:g}"/>')

    # --- условные обозначения (выводы на расстоянии L/2 от центра) -----------------------
    def res(self, x, y, o="v", L=40):
        h = L / 2
        if o == "v":
            self.line((x, y - h), (x, y - 13))
            self.line((x, y + 13), (x, y + h))
            self.rect(x - 5, y - 13, 10, 26, "k-bw", 0)
        else:
            self.line((x - h, y), (x - 13, y))
            self.line((x + 13, y), (x + h, y))
            self.rect(x - 13, y - 5, 26, 10, "k-bw", 0)

    def cap(self, x, y, o="v", L=40, pol=False):
        h = L / 2
        if o == "v":
            self.line((x, y - h), (x, y - 4))
            self.line((x, y + 4), (x, y + h))
            self.line((x - 11, y - 4), (x + 11, y - 4))
            self.line((x - 11, y + 4), (x + 11, y + 4))
            if pol:
                self.text(x - 15, y - 7, "+", "m", "k-tb")
        else:
            self.line((x - h, y), (x - 4, y))
            self.line((x + 4, y), (x + h, y))
            self.line((x - 4, y - 11), (x - 4, y + 11))
            self.line((x + 4, y - 11), (x + 4, y + 11))
            if pol:
                self.text(x - 10, y - 13, "+", "m", "k-tb")

    def led(self, x, y, o="d", L=40):
        """Светодиод: o='d' — анод сверху, катод снизу; o='r' — анод слева."""
        h = L / 2
        if o == "d":
            self.line((x, y - h), (x, y - 8))
            self.line((x, y + 7), (x, y + h))
            self.raw(f'<polygon class="k-bw" style="stroke:var(--ink,#14211b);stroke-width:1.5" points="{x-9},{y-8} {x+9},{y-8} {x},{y+7}"/>')
            self.line((x - 9, y + 7), (x + 9, y + 7))
            for dy in (-6, 1):
                self.arrow((x + 9, y + dy), (x + 18, y + dy - 7), cls="k-th", size=6)
        else:
            self.line((x - h, y), (x - 8, y))
            self.line((x + 7, y), (x + h, y))
            self.raw(f'<polygon class="k-bw" style="stroke:var(--ink,#14211b);stroke-width:1.5" points="{x-8},{y-9} {x-8},{y+9} {x+7},{y}"/>')
            self.line((x + 7, y - 9), (x + 7, y + 9))
            for dx in (-5, 2):
                self.arrow((x + dx, y - 10), (x + dx + 7, y - 19), cls="k-th", size=6)

    def bat(self, x, y, L=40):
        """Батарея (элемент) вертикально, «+» сверху."""
        h = L / 2
        self.line((x, y - h), (x, y - 4))
        self.line((x, y + 4), (x, y + h))
        self.line((x - 13, y - 4), (x + 13, y - 4))
        self.raw(f'<line x1="{x-6}" y1="{y+4}" x2="{x+6}" y2="{y+4}" style="stroke:var(--ink,#14211b);stroke-width:4"/>')
        self.text(x - 18, y - 7, "+", "m", "k-tb")

    def ind(self, x, y, L=60):
        """Катушка индуктивности горизонтально."""
        h = L / 2
        self.line((x - h, y), (x - 20, y))
        self.line((x + 20, y), (x + h, y))
        self.path(f"M{x-20},{y} a5,5 0 0 1 10,0 a5,5 0 0 1 10,0 a5,5 0 0 1 10,0 a5,5 0 0 1 10,0")

    def gnd(self, x, y):
        self.line((x, y), (x, y + 8))
        self.line((x - 11, y + 8), (x + 11, y + 8))
        self.line((x - 7, y + 12), (x + 7, y + 12))
        self.line((x - 3, y + 16), (x + 3, y + 16))

    def nc(self, x, y):
        """Знак «не подключено» (крестик KiCad)."""
        self.line((x - 4, y - 4), (x + 4, y + 4), cls="k-th")
        self.line((x - 4, y + 4), (x + 4, y - 4), cls="k-th")

    def ic(self, x, y, w, h, title, pins, sub=None, plen=20):
        """Микросхема: pins = [(сторона l/r/t/b, смещение от левого/верхнего угла, номер, имя)].
        Возвращает словарь имя -> (x, y) конца вывода."""
        self.rect(x, y, w, h, "k-bw", 2)
        ends = {}
        for side, off, num, name in pins:
            if side == "l":
                px, py, ex, ey = x, y + off, x - plen, y + off
                self.text(x + 6, py + 4.5, name, "s", "k-t")
                self.text(x - plen / 2, py - 4, num, "m", "k-tp")
            elif side == "r":
                px, py, ex, ey = x + w, y + off, x + w + plen, y + off
                self.text(x + w - 6, py + 4.5, name, "e", "k-t")
                self.text(x + w + plen / 2, py - 4, num, "m", "k-tp")
            elif side == "t":
                px, py, ex, ey = x + off, y, x + off, y - plen
                self.text(px, y + 16, name, "m", "k-t")
                self.text(px + 4, y - plen / 2 + 4, num, "s", "k-tp")
            else:
                px, py, ex, ey = x + off, y + h, x + off, y + h + plen
                self.text(px, y + h - 7, name, "m", "k-t")
                self.text(px + 4, y + h + plen / 2 + 4, num, "s", "k-tp")
            self.line((px, py), (ex, ey))
            ends[name] = (ex, ey)
        cy = y + h / 2 + (0 if not sub else -8)
        self.text(x + w / 2, cy + 5, title, "m", "k-tb")
        if sub:
            self.text(x + w / 2, cy + 21, sub, "m", "k-ts")
        return ends

    # --- вывод ------------------------------------------------------------------------
    def svg(self):
        body = "\n".join(self.e)
        lab = html.escape(self.label, quote=True)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                f'width="{self.w}" height="{self.h}" role="img" aria-label="{lab}">\n'
                f'<title>{esc(self.label)}</title>\n<style>{CSS}</style>\n{body}\n</svg>\n')
