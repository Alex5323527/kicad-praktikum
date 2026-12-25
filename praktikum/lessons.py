"""Автопроверка практики уроков курса: проверяется результат в файлах проекта ученика.

Правило курса — «проверять результат, а не нажатия»: схема, плата и файлы для завода
читаются как есть, плюс отчёты kicad-cli (ERC, DRC с паритетом, список цепей).
Модуль pcbnew здесь не нужен: в KiCad 11 его уже не будет, а файлы и kicad-cli останутся.

Урок узнаётся по имени проекта (`urok-0-4`, `blinky555`, копия `pic_programmer`).
Каждое задание урока — список критериев; у критерия: что требуется, функция проверки,
подсказка «как исправить» со ссылкой на урок. То, что проверить по файлам нельзя
(«объясните, почему…»), выводится списком «проверьте сами».
"""
import contextlib
import fnmatch
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import sexpr
from .paths import demos_dir, kicad_cli
from .rutext import ru, ru_lessons

NO_COPY = {"gerber", "gerbers", "plots", "3dshapes", "3d_shapes", "решения"}


# --- значения деталей ----------------------------------------------------------------

_MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "R": 1.0, "": 1.0}


def parse_value(text):
    """'4k7' → 4700, '47µF' → 4.7e-5, '100n' → 1e-7, '470 Ом' → 470. Не число → None."""
    s = str(text or "").strip().replace(",", ".").replace("µ", "u").replace("μ", "u")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([pnumkKMR]?)(\d*)", s)
    if not m:
        return None
    whole, mult, frac = m.groups()
    num = float(whole + ("." + frac if frac and "." not in whole else ""))
    return num * _MULT[mult]


def same_value(text, target):
    v = parse_value(text)
    return v is not None and abs(v - target) <= target * 0.001


# --- факты о проекте --------------------------------------------------------------------

class Project:
    """Ленивая сводка проекта: каждая тяжёлая операция (ERC, DRC, цепи) — один раз."""

    def __init__(self, board_path, snapshot=None):
        self.pcb_path = Path(board_path).resolve()
        self.folder = self.pcb_path.parent
        self.name = self.pcb_path.stem
        # имя проекта может отличаться от имени платы (multichannel_mixer-unrouted.kicad_pcb
        # в проекте multichannel_mixer): тогда схема и настройки — от единственного .kicad_pro
        base = self.name
        if not (self.folder / f"{base}.kicad_pro").exists():
            pros = list(self.folder.glob("*.kicad_pro"))
            if len(pros) == 1:
                base = pros[0].stem
        self.base = base
        self.sch_path = self.folder / f"{base}.kicad_sch"
        self.pro_path = self.folder / f"{base}.kicad_pro"
        self.snapshot = snapshot
        self._c = {}
        self._tmp = None

    def close(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    def _once(self, key, fn):
        if key not in self._c:
            self._c[key] = fn()
        return self._c[key]

    # файлы
    @property
    def has_sch(self):
        return self.sch_path.exists()

    @property
    def has_pcb(self):
        return self.pcb_path.exists() or bool(self.snapshot)

    def pro(self):
        def f():
            try:
                return json.loads(self.pro_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {}
        return self._once("pro", f)

    def copy(self):
        """Копия проекта во временной папке (с платой из редактора, если дан снимок)."""
        if self._tmp is None:
            self._tmp = Path(tempfile.mkdtemp(prefix="praktikum_urok_"))
            for f in self.folder.iterdir():
                if f.name in NO_COPY or f.name.startswith("_praktikum") or f.name.endswith("-backups"):
                    continue
                if f.is_dir():
                    if f.suffix == ".pretty":
                        shutil.copytree(f, self._tmp / f.name)
                elif f.suffix in (".kicad_sch", ".kicad_pro", ".kicad_dru", ".kicad_sym") or \
                        f.name in ("fp-lib-table", "sym-lib-table"):
                    shutil.copyfile(f, self._tmp / f.name)
            # плата ученика — под именем проекта, чтобы kicad-cli нашёл схему для сверки
            src = self.snapshot or (self.pcb_path if self.pcb_path.exists() else None)
            if src:
                shutil.copyfile(src, self._tmp / f"{self.base}.kicad_pcb")
            dru = self.folder / f"{self.name}.kicad_dru"
            if dru.exists():
                shutil.copyfile(dru, self._tmp / f"{self.base}.kicad_dru")
        return self._tmp

    def board(self):
        """Плата ученика как есть (из редактора или с диска)."""
        return self._once("board", lambda: Board(sexpr.load(self.snapshot or self.pcb_path)))

    def drc(self):
        """DRC kicad-cli с паритетом и перезаливкой на копии; заодно перезалитая плата."""
        def f():
            tmp = self.copy()
            pcb = tmp / f"{self.base}.kicad_pcb"
            out = tmp / "_drc.json"
            _cli(["pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
                  "--refill-zones", "--save-board", "-o", str(out), str(pcb)])
            data = json.loads(out.read_text(encoding="utf-8"))
            res = {"errors": [], "warnings": [], "unconnected": [], "parity": []}
            for v in data.get("violations") or []:
                res["errors" if v.get("severity") == "error" else "warnings"].append(_item(v))
            res["unconnected"] = [_item(v) for v in data.get("unconnected_items") or []]
            res["parity"] = [_item(v) for v in data.get("schematic_parity") or []]
            res["filled"] = Board(sexpr.load(pcb))
            return res
        return self._once("drc", f)

    def erc(self):
        def f():
            out = self.copy() / "_erc.json"
            _cli(["sch", "erc", "--format", "json", "--severity-all", "-o", str(out),
                  str(self.copy() / self.sch_path.name)])
            data = json.loads(out.read_text(encoding="utf-8"))
            items = [_item(v) for s in data.get("sheets") or [] for v in s.get("violations") or []]
            return {"errors": [i for i in items if i["severity"] == "error"],
                    "warnings": [i for i in items if i["severity"] != "error"]}
        return self._once("erc", f)

    def net(self):
        """Список цепей схемы (kicad-cli): детали и цепи."""
        return self._once("net", lambda: Netlist(self))


def _cli(args):
    subprocess.run([str(kicad_cli())] + args, capture_output=True, text=True, timeout=600,
                   stdin=subprocess.DEVNULL, creationflags=0x08000000 if os.name == "nt" else 0)


def _item(v):
    return {"type": v.get("type", "?"), "severity": v.get("severity", "?"),
            "description": v.get("description", ""),
            "items": [i.get("description", "") for i in v.get("items") or []]}


class Netlist:
    def __init__(self, prj):
        out = prj.copy() / "_net.net"
        _cli(["sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out),
              str(prj.copy() / prj.sch_path.name)])
        root = sexpr.load(out)
        self.comps = {}
        for c in sexpr.walk(root, "comp"):
            ls = sexpr.kid(c, "libsource")
            fl = sexpr.kid(c, "fields")
            fields = {str(sexpr.val(f, "name", "")): (str(f[-1]) if len(f) > 2 else "")
                      for f in (sexpr.kids(fl, "field") if fl else [])}
            sp = sexpr.kid(c, "sheetpath")
            self.comps[str(sexpr.val(c, "ref"))] = {
                "value": str(sexpr.val(c, "value", "")), "footprint": str(sexpr.val(c, "footprint", "")),
                "lib": f"{sexpr.val(ls, 'lib', '')}:{sexpr.val(ls, 'part', '')}" if ls else "",
                "fields": fields, "sheet": str(sexpr.val(sp, "names", "/")) if sp else "/",
                "dnp": any(str(sexpr.val(p, "name", "")) == "dnp" for p in sexpr.kids(c, "property"))}
        self.nets = {}
        self.pin = {}
        for n in sexpr.walk(root, "net"):
            nm = str(sexpr.val(n, "name", ""))
            nodes = [(str(sexpr.val(x, "ref")), str(sexpr.val(x, "pin"))) for x in sexpr.kids(n, "node")]
            self.nets[nm] = nodes
            for rp in nodes:
                self.pin[rp] = nm

    def by_part(self, part):
        """Обозначения деталей с символом part (имя без библиотеки, например 'R')."""
        return sorted(r for r, c in self.comps.items() if c["lib"].split(":")[-1] == part)

    def net_of(self, ref, pin):
        return self.pin.get((ref, str(pin)))

    def between(self, ref):
        """Цепи выводов детали (по номерам выводов)."""
        return {p: n for (r, p), n in self.pin.items() if r == ref}


# --- плата ----------------------------------------------------------------------------

def _net_name(node):
    n = sexpr.kid(node, "net")
    if n is None:
        return ""
    return str(n[-1]) if len(n) > 1 else ""


def _rot(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


class Board:
    def __init__(self, root):
        self.root = root
        self.fps = []
        for f in sexpr.kids(root, "footprint"):
            fx, fy, fa = sexpr.xy(f) or (0, 0, 0)
            pads = []
            for p in sexpr.kids(f, "pad"):
                px, py, pa = sexpr.xy(p) or (0, 0, 0)
                dx, dy = _rot(px, py, fa)
                drill = sexpr.kid(p, "drill")
                sz = sexpr.kid(p, "size")
                w, h = (float(sz[1]), float(sz[2])) if sz and len(sz) > 2 else (0.0, 0.0)
                if round(pa) % 180 == 90:  # угол площадки в файле уже с поворотом посадочного места
                    w, h = h, w
                elif round(pa) % 90:
                    w = h = max(w, h)
                pads.append({"num": str(p[1]), "net": _net_name(p), "pos": (fx + dx, fy + dy),
                             "type": str(p[2]) if len(p) > 2 else "", "size": (w, h),
                             "drill": float(drill[1]) if drill and len(drill) > 1 and _isnum(drill[1]) else 0.0})
            self.fps.append({"ref": str(sexpr.prop(f, "Reference", "")), "value": str(sexpr.prop(f, "Value", "")),
                             "fpid": str(f[1]), "layer": str(sexpr.val(f, "layer", "F.Cu")), "pos": (fx, fy),
                             "pads": pads, "node": f})
        self.tracks = []
        for s in sexpr.kids(root, "segment") + sexpr.kids(root, "arc"):
            a, b, m = (sexpr.xy(s, k) for k in ("start", "end", "mid"))
            a, b = (a or (0, 0))[:2], (b or (0, 0))[:2]
            length = dist(a, m[:2]) + dist(m[:2], b) if m else dist(a, b)
            self.tracks.append({"net": _net_name(s), "width": float(sexpr.val(s, "width", 0)),
                                "layer": str(sexpr.val(s, "layer", "")), "a": a, "b": b, "len": length})
        self.vias = [{"net": _net_name(v), "pos": (sexpr.xy(v) or (0, 0))[:2]} for v in sexpr.kids(root, "via")]
        self.zones = []
        for z in sexpr.kids(root, "zone"):
            layers = [str(x) for x in (sexpr.kid(z, "layers") or [])[1:]] or [str(sexpr.val(z, "layer", ""))]
            keep = sexpr.kid(z, "keepout")
            fills = {}
            for fp in sexpr.kids(z, "filled_polygon"):
                ly = str(sexpr.val(fp, "layer", ""))
                fills[ly] = fills.get(ly, 0) + 1
            self.zones.append({"net": _net_name(z), "name": str(sexpr.val(z, "name", "")),
                               "layers": layers, "fills": fills,
                               "keepout": {str(k[0]): str(k[1]) for k in sexpr.kids(keep)} if keep else None,
                               "island": str(sexpr.val(sexpr.kid(z, "fill") or ["fill"], "island_removal_mode", "0")),
                               "pts": _zone_pts(z)})
        self.texts = []
        for t in sexpr.kids(root, "gr_text"):
            eff = sexpr.kid(t, "effects")
            size = sexpr.kid(sexpr.kid(eff, "font") or ["font"], "size") if eff else None
            self.texts.append({"text": str(t[1]), "layer": str(sexpr.val(t, "layer", "")),
                               "height": float(size[1]) if size else 0.0})

    def fp(self, ref):
        return next((f for f in self.fps if f["ref"] == ref), None)

    def pad(self, ref, num):
        f = self.fp(ref)
        return next((p for p in f["pads"] if p["num"] == str(num)), None) if f else None

    def outline(self):
        """Рамка контура Edge.Cuts: (x0, y0, x1, y1) или None."""
        xs, ys = [], []
        for kind in ("gr_rect", "gr_line", "gr_arc", "gr_poly", "gr_circle"):
            for g in sexpr.kids(self.root, kind):
                if str(sexpr.val(g, "layer", "")) != "Edge.Cuts":
                    continue
                for key in ("start", "end", "mid", "center"):
                    p = sexpr.xy(g, key)
                    if p:
                        xs.append(p[0])
                        ys.append(p[1])
                for xy in sexpr.walk(g, "xy"):
                    xs.append(float(xy[1]))
                    ys.append(float(xy[2]))
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _isnum(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _zone_pts(z):
    poly = sexpr.kid(z, "polygon")
    return [(float(x[1]), float(x[2])) for x in sexpr.walk(poly, "xy")] if poly else []


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pad_gap(p, q):
    """Зазор между краями двух площадок (прямоугольники по осям), мм."""
    dx = abs(p["pos"][0] - q["pos"][0]) - (p["size"][0] + q["size"][0]) / 2
    dy = abs(p["pos"][1] - q["pos"][1]) - (p["size"][1] + q["size"][1]) / 2
    return math.hypot(max(dx, 0.0), max(dy, 0.0))


def point_pad_dist(pt, p):
    """Расстояние от точки до края площадки (0 — точка на площадке), мм."""
    dx = abs(pt[0] - p["pos"][0]) - p["size"][0] / 2
    dy = abs(pt[1] - p["pos"][1]) - p["size"][1] / 2
    return math.hypot(max(dx, 0.0), max(dy, 0.0))


def seg_dist(pt, a, b):
    """Расстояние от точки до отрезка ab, мм."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((pt[0] - a[0]) * vx + (pt[1] - a[1]) * vy) / L2))
    return dist(pt, (a[0] + t * vx, a[1] + t * vy))


# --- критерии ---------------------------------------------------------------------------
# Функция критерия: (prj) → (ok, подробности). ok = None — проверить пока нельзя
# (например, платы ещё нет); такой критерий не засчитан, но и не «ошибка».

class Need(Exception):
    """Для проверки не хватает файла: схема или плата ещё не созданы."""


def need_sch(prj):
    if not prj.has_sch:
        raise Need(f"нет схемы {prj.sch_path.name}")


def need_pcb(prj):
    if not prj.has_pcb:
        raise Need(f"нет платы {prj.pcb_path.name}")


def _short(items, n=3):
    out = "; ".join(f"{i['description']}" + (f" ({', '.join(i['items'][:2])})" if i["items"] else "")
                    for i in items[:n])
    return out + (f"; и ещё {len(items) - n}" if len(items) > n else "")


def c_erc(warnings_too):
    def f(prj):
        need_sch(prj)
        e = prj.erc()
        bad = e["errors"] + (e["warnings"] if warnings_too else [])
        if bad:
            return False, f"ERC: ошибок {len(e['errors'])}, предупреждений {len(e['warnings'])}. {_short(bad)}"
        return True, f"ERC: 0 ошибок, {len(e['warnings'])} предупреждений"
    return f


def c_drc_errors(ignore=(), warnings_too=False):
    def f(prj):
        need_pcb(prj)
        d = prj.drc()
        bad = [i for i in d["errors"] + (d["warnings"] if warnings_too else []) if i["type"] not in ignore]
        if bad:
            return False, f"DRC: нарушений {len(bad)}. {_short(bad)}"
        return True, "DRC: 0 ошибок" + ("" if not d["warnings"] else f", предупреждений {len(d['warnings'])}")
    return f


def c_drc_no(types, what):
    def f(prj):
        need_pcb(prj)
        bad = [i for i in prj.drc()["errors"] + prj.drc()["warnings"] if i["type"] in types]
        return (False, f"{what}: {len(bad)}. {_short(bad)}") if bad else (True, f"{what}: нет")
    return f


def c_unrouted(net=None):
    def f(prj):
        need_pcb(prj)
        u = prj.drc()["unconnected"]
        if net:
            u = [i for i in u if any(f"[{net}]" in x for x in i["items"])]
        return (False, f"неразведённых соединений: {len(u)}. {_short(u, 2)}") if u else \
            (True, "неразведённых соединений: 0")
    return f


def c_parity(prj):
    need_pcb(prj)
    need_sch(prj)
    p = prj.drc()["parity"]
    return (False, f"расхождений со схемой: {len(p)}. {_short(p)}") if p else (True, "плата совпадает со схемой")


def c_parts(expected):
    """expected: {символ: число}, например {'R': 3}. Считается по списку цепей схемы."""
    def f(prj):
        need_sch(prj)
        net = prj.net()
        miss = []
        for part, n in expected.items():
            got = len(net.by_part(part))
            if got < n:
                miss.append(f"{part}: {got} из {n}")
        return (False, "не хватает символов — " + ", ".join(miss)) if miss else \
            (True, "все символы на месте: " + ", ".join(f"{k} ×{v}" for k, v in expected.items()))
    return f


def c_annotated(prj):
    need_sch(prj)
    bad = sorted(r for r in prj.net().comps if "?" in r)
    return (False, "без номера: " + ", ".join(bad)) if bad else (True, "у всех деталей есть номера")


def c_footprints(table, alt=None):
    """table: {символ: посадочное место}; alt: {символ: шаблон fnmatch допустимой замены}."""
    def f(prj):
        need_sch(prj)
        net = prj.net()
        bad = []
        for ref, c in sorted(net.comps.items()):
            part = c["lib"].split(":")[-1]
            want = table.get(part)
            if want is None:
                continue
            fp = c["footprint"]
            if not fp:
                bad.append(f"{ref} — посадочное место не назначено")
            elif fp != want and not (alt and part in alt and fnmatch.fnmatch(fp, alt[part])):
                bad.append(f"{ref} — {fp} (нужен {want})")
        return (False, "; ".join(bad)) if bad else (True, "посадочные места назначены по таблице")
    return f


def c_track_min(width, nets=None, label="дорожки"):
    def f(prj):
        need_pcb(prj)
        tr = [t for t in prj.board().tracks if nets is None or t["net"] in nets]
        if not tr:
            return None, f"{label}: дорожек ещё нет"
        thin = [t for t in tr if t["width"] < width - 1e-6]
        if thin:
            ws = sorted({t["width"] for t in thin})
            return False, f"{label}: {len(thin)} отрезков тоньше {width:g} мм (ширины {', '.join(f'{w:g}' for w in ws)})"
        return True, f"{label}: все не тоньше {width:g} мм"
    return f


def c_zone(net, layer, filled_in_file=True):
    def f(prj):
        need_pcb(prj)
        zs = [z for z in prj.board().zones if z["net"] == net and layer in z["layers"] and not z["keepout"]]
        if not zs:
            return False, f"нет полигона цепи {net} на слое {layer}"
        if filled_in_file and not any(z["fills"].get(layer) for z in zs):
            return False, f"полигон {net} на {layer} есть, но не залит: нажмите B и сохраните"
        return True, f"полигон {net} на {layer} залит"
    return f


def c_zone_one_piece(net, layer):
    def f(prj):
        need_pcb(prj)
        zs = [z for z in prj.drc()["filled"].zones if z["net"] == net and layer in z["layers"] and not z["keepout"]]
        if not zs:
            return False, f"нет полигона цепи {net} на слое {layer}"
        n = sum(z["fills"].get(layer, 0) for z in zs)
        if n == 0:
            return False, f"полигон {net} после заливки пустой"
        if n > 1:
            return False, f"земля на {layer} из {n} кусков: дорожки на этом слое режут её (урок 9)"
        return True, f"земля на {layer} одним куском"
    return f


def c_outline(w, h, tol=1.0):
    def f(prj):
        need_pcb(prj)
        o = prj.board().outline()
        if not o:
            return False, "нет контура на слое Edge.Cuts"
        bw, bh = o[2] - o[0], o[3] - o[1]
        ok = (abs(bw - w) <= tol and abs(bh - h) <= tol) or (abs(bw - h) <= tol and abs(bh - w) <= tol)
        bad = [i for i in prj.drc()["errors"] + prj.drc()["warnings"] if i["type"] == "invalid_outline"]
        if bad:
            return False, f"контур не замкнут: {_short(bad, 1)}"
        return (True, f"контур {bw:g} × {bh:g} мм") if ok else \
            (False, f"контур {bw:g} × {bh:g} мм, а нужен {w:g} × {h:g} (±{tol:g})")
    return f


def c_side(ref_side):
    """ref_side: {обозначение: 'F'|'B'}."""
    def f(prj):
        need_pcb(prj)
        bad = []
        for ref, side in ref_side.items():
            fp = prj.board().fp(ref)
            if fp is None:
                bad.append(f"{ref} нет на плате")
            elif not fp["layer"].startswith(side + "."):
                bad.append(f"{ref} на стороне {'верхней' if fp['layer'].startswith('F') else 'нижней'}")
        return (False, "; ".join(bad)) if bad else (True, "стороны деталей верные")
    return f


def holes(board):
    return [f for f in board.fps if f["fpid"].startswith("MountingHole:")]


def c_holes(n, edge_min=None):
    def f(prj):
        need_pcb(prj)
        hs = holes(prj.board())
        if len(hs) < n:
            return False, f"крепёжных отверстий (MountingHole) на плате: {len(hs)} из {n}"
        if edge_min is not None:
            o = prj.board().outline()
            if o:
                bad = []
                for h in hs:
                    r = max((p["drill"] for p in h["pads"]), default=3.2) / 2
                    x, y = h["pos"]
                    e = min(x - o[0], o[2] - x, y - o[1], o[3] - y) - r
                    if e < edge_min - 1e-6:
                        bad.append(f"{h['ref']}: {e:.1f} мм")
                if bad:
                    return False, f"отверстия ближе {edge_min:g} мм к краю — " + ", ".join(bad)
        return True, f"крепёжных отверстий: {len(hs)}"
    return f


def c_gerbers(folder="gerber", need=("F_Cu", "B_Cu", "Edge_Cuts"), n_min=0, drills=1):
    def f(prj):
        d = prj.folder / folder
        if not d.is_dir():
            return False, f"нет папки {d}"
        files = [x.name for x in d.iterdir() if x.is_file()]
        ger = [x for x in files if re.search(r"\.(gbr|g[tb][lospa]|gm\d+|gko)$", x, re.I) and "drl_map" not in x]
        drl = [x for x in files if x.lower().endswith(".drl")]
        miss = [k for k in need if not any(k.lower() in g.lower() for g in ger)]
        if miss:
            return False, f"в {d} нет слоёв: {', '.join(miss)}"
        if len(ger) < n_min:
            return False, f"файлов Gerber {len(ger)} из {n_min}"
        if len(drl) < drills:
            return False, f"файлов сверловки (.drl) {len(drl)} из {drills}"
        return True, f"Gerber: {len(ger)}, сверловка: {len(drl)}"
    return f


def c_zip(n_ger=9, n_drl=2):
    def f(prj):
        import zipfile
        zips = list(prj.folder.glob("*.zip")) + list((prj.folder / "gerber").glob("*.zip"))
        zips = [z for z in zips if not z.name.startswith(".praktikum")]
        if not zips:
            return False, "архив .zip с файлами для завода не найден (папка проекта или gerber)"
        z = max(zips, key=lambda p: p.stat().st_mtime)
        names = zipfile.ZipFile(z).namelist()
        ger = [x for x in names if re.search(r"\.(gbr|g[tb][lospa]|gm\d+|gko)$", x, re.I) and "drl_map" not in x]
        drl = [x for x in names if x.lower().endswith(".drl")]
        if len(ger) < n_ger or len(drl) < n_drl:
            return False, f"в {z.name}: Gerber {len(ger)} из {n_ger}, сверловки {len(drl)} из {n_drl}"
        return True, f"{z.name}: Gerber {len(ger)}, сверловки {len(drl)}"
    return f


def c_value(ref_part, target, label):
    """Номинал детали: ref_part — обозначение; target — число."""
    def f(prj):
        need_sch(prj)
        c = prj.net().comps.get(ref_part)
        if not c:
            return False, f"{ref_part} нет в схеме"
        return (True, f"{label}: {c['value']}") if same_value(c["value"], target) else \
            (False, f"{label}: {c['value'] or 'пусто'}")
    return f


def c_board_value(ref, target, label):
    def f(prj):
        need_pcb(prj)
        fp = prj.board().fp(ref)
        if not fp:
            return False, f"{ref} нет на плате"
        return (True, f"{label} на плате: {fp['value']}") if same_value(fp["value"], target) else \
            (False, f"{label} на плате: {fp['value']} — обновите плату из схемы (F8)")
    return f


# --- netclass и правила ----------------------------------------------------------------

def netclasses(pro):
    return {c.get("name"): c for c in (pro.get("net_settings") or {}).get("classes") or []}


def class_of(pro, net):
    ns = pro.get("net_settings") or {}
    for a, c in (ns.get("netclass_assignments") or {}).items():
        if a == net:
            return c if isinstance(c, str) else (c[0] if c else None)
    for p in ns.get("netclass_patterns") or []:
        pat = p.get("pattern", "")
        for cand in (net, net.lstrip("/")):
            if fnmatch.fnmatchcase(cand, pat) or (pat.startswith("/") and fnmatch.fnmatchcase("/" + cand, pat)):
                return p.get("netclass")
            with contextlib.suppress(re.error):
                if re.fullmatch(pat, cand):
                    return p.get("netclass")
    return "Default"


def c_netclass(name, track=None, clearance=None):
    def f(prj):
        c = netclasses(prj.pro()).get(name)
        if c is None:
            return False, f"класса цепей {name} нет (Файл → Параметры платы → Классы цепей; File → Board Setup → Net Classes)"
        bad = []
        if track is not None and abs(float(c.get("track_width", 0)) - track) > 1e-6:
            bad.append(f"ширина {c.get('track_width')} (нужно {track:g})")
        if clearance is not None and abs(float(c.get("clearance") or 0) - clearance) > 1e-6:
            bad.append(f"зазор {c.get('clearance', 'не задан')} (нужно {clearance:g})")
        return (False, f"класс {name}: " + ", ".join(bad)) if bad else (True, f"класс {name} настроен")
    return f


def c_class_nets(cls, nets):
    def f(prj):
        bad = [n for n in nets if class_of(prj.pro(), n) != cls]
        return (False, f"не в классе {cls}: {', '.join(bad)} (шаблоны внизу Net Classes)") if bad else \
            (True, f"{', '.join(nets)} — в классе {cls}")
    return f


DEFAULT_RULES = {"min_clearance": 0.0, "min_track_width": 0.2, "min_via_diameter": 0.5,
                 "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.5}


def c_constraints(prj):
    rules = ((prj.pro().get("board") or {}).get("design_settings") or {}).get("rules") or {}
    changed = [k for k, v in DEFAULT_RULES.items() if k in rules and abs(float(rules[k]) - v) > 1e-6]
    if not changed:
        return False, "«Ограничения» (Constraints) не менялись — внесите числа завода (Файл → Параметры платы → Ограничения; File → Board Setup → Constraints)"
    if float(rules.get("min_clearance", 0)) <= 0:
        return False, "минимальный зазор 0 — впишите зазор завода"
    return True, "Constraints изменены: " + ", ".join(f"{k} = {rules[k]}" for k in changed) + \
        ". Сверка чисел с сайтом завода — на вас"


def c_sizes(tracks, vias):
    def f(prj):
        ds = (prj.pro().get("board") or {}).get("design_settings") or {}
        tw = [float(x) for x in ds.get("track_widths") or []]
        vd = [(float(v.get("diameter", 0)), float(v.get("drill", 0))) for v in ds.get("via_dimensions") or []]
        miss = [f"дорожка {t:g}" for t in tracks if not any(abs(t - x) < 1e-6 for x in tw)]
        miss += [f"переход {d:g}/{h:g}" for d, h in vias if not any(abs(d - a) < 1e-6 and abs(h - b) < 1e-6
                                                                     for a, b in vd)]
        return (False, "в Pre-defined Sizes нет: " + ", ".join(miss)) if miss else (True, "размеры заданы")
    return f


# --- описание уроков ---------------------------------------------------------------------

def C(text, fn, how):
    return {"text": text, "fn": fn, "how": how}


U04 = {
    "project": "urok-0-4", "lesson": "0.4", "title": "Первая плата за вечер",
    "tasks": [
        {"key": "А", "title": "Сделайте это сами", "required": True, "checks": [
            C("ERC: 0 ошибок", c_erc(False),
              "Схема → Проверка → Проверка электрических правил (Inspect → Electrical Rules Checker). «Вход питания не подключён ни к одному выходу питания» (Input Power pin not driven) лечится символом PWR_FLAG на VCC и GND (шаг 4)."),
            C("В схеме батарейка, резистор, светодиод", c_parts({"Battery_Cell": 1, "R": 1, "LED": 1}),
              "Символы Device:Battery_Cell, Device:R, Device:LED (шаг 2)."),
            C("Посадочные места по таблице шага 3", c_footprints({
                "Battery_Cell": "Battery:BatteryHolder_Keystone_1058_1x2032", "LED": "LED_THT:LED_D5.0mm",
                "R": "Resistor_THT:R_Axial_DIN0309_L9.0mm_D3.2mm_P12.70mm_Horizontal"}),
              "«Назначить посад. места» (Assign Footprints) в схеме, затем F8 на плате (шаг 3)."),
            C("Контур 40 × 35 мм", c_outline(40, 35), "Слой Edge.Cuts, прямоугольник, сетка 1 мм (шаг 6)."),
            C("Держатель батарейки снизу, R и LED сверху", c_side({"BT1": "B", "R1": "F", "D1": "F"}),
              "Выделите держатель, M, затем F — он уйдёт на нижнюю сторону (шаг 7)."),
            C("Дорожки не тоньше 0.4 мм", c_track_min(0.4),
              "Файл → Параметры платы → Классы цепей (File → Board Setup → Net Classes): Default 0.4 мм (шаг 5). Готовую дорожку: E → ширина."),
            C("Полигон GND на B.Cu залит", c_zone("GND", "B.Cu"),
              "Слой B.Cu, Ctrl+Shift+Z, цепь GND, обвести плату, B (шаг 9)."),
            C("DRC: 0 ошибок", c_drc_errors(), "Проверка → Проверка правил проектирования (Inspect → Design Rules Checker), оба флажка (шаг 10)."),
            C("Неразведённых соединений: 0", c_unrouted(), "Счётчик «Не разведено» (Unrouted) внизу слева должен стать 0 (шаг 8)."),
            C("Плата совпадает со схемой (паритет)", c_parity,
              "Сохраните схему, на плате F8 → «Обновить плату» (Update PCB) (раздел «Две главные проверки»)."),
            C("Файлы Gerber и сверловки в папке gerber", c_gerbers(),
              "Файл → Чертить (File → Plot): папка gerber, «Чертить» (Plot), затем «Сформировать файлы сверловки» (Generate Drill Files) (шаг 12)."),
        ]},
        {"key": "В", "title": "Изменение", "required": False, "checks": [
            C("R1 = 470 Ом в схеме", c_value("R1", 470, "R1"), "В схеме E на R1 → 470."),
            C("R1 = 470 Ом на плате", c_board_value("R1", 470, "R1"), "На плате F8 → «Обновить плату» (Update PCB)."),
            C("Два крепёжных отверстия", c_holes(2),
              "В схему — Mechanical:MountingHole ×2 с посадочным местом MountingHole:MountingHole_3.2mm_M3, затем F8."),
            C("DRC: 0 ошибок", c_drc_errors(), "Переразместите детали и снова DRC."),
        ]},
    ],
    "manual": ["Б. Объясните, почему после B ошибки исчезли.",
               "Г. Через неделю — с нуля, без подсказки, засеките время."],
}


# --- проект 1 (мигалка), уроки 2–8 ------------------------------------------------------

B_TABLE = {"NE555P": "Package_DIP:DIP-8_W7.62mm",
           "R": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
           "C_Polarized": "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm",
           "C": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
           "LED": "LED_THT:LED_D5.0mm",
           "Conn_01x02": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"}


def _u1(net):
    refs = net.by_part("NE555P")
    if not refs:
        raise Need("в схеме нет Timer:NE555P")
    return refs[0]


def _two(net, ref):
    pins = net.between(ref)
    return set(pins.values()), pins


def _find_rc(net, part, a, b, value=None):
    """Деталь part, соединяющая цепи a и b (и с номиналом value)."""
    for r in net.by_part(part):
        nets, _ = _two(net, r)
        if nets == {a, b} and (value is None or same_value(net.comps[r]["value"], value)):
            return r
    return None


def b_topology(prj):
    """Схема мигалки соединена как в проекте 1 (по списку цепей, без привязки к номерам)."""
    need_sch(prj)
    net = prj.net()
    u = _u1(net)
    n = {p: net.net_of(u, p) for p in "12345678"}
    vcc, gnd = n["8"], n["1"]
    bad = []
    if not vcc or "9V" not in vcc:
        bad.append(f"вывод 8 {u} не на +9V")
    if n["4"] != vcc:
        bad.append(f"вывод 4 (сброс) {u} не на питании")
    if not gnd or "GND" not in gnd.upper():
        bad.append(f"вывод 1 {u} не на GND")
    if n["2"] != n["6"]:
        bad.append("выводы 2 и 6 не соединены")
    elif "THR" not in (n["2"] or "").upper():
        bad.append("цепь выводов 2 и 6 без метки THR")
    if "OUT" not in (n["3"] or "").upper():
        bad.append("цепь вывода 3 без метки OUT")
    checks = [("R", vcc, n["7"], 1e3, "1 кОм между питанием и выводом 7"),
              ("R", n["7"], n["6"], 15e3, "15 кОм между выводами 7 и 6"),
              ("C_Polarized", n["6"], gnd, 47e-6, "47 мкФ между THR и GND"),
              ("C", n["5"], gnd, 10e-9, "10 нФ между выводом 5 и GND"),
              ("C", vcc, gnd, 100e-9, "100 нФ между +9V и GND")]
    for part, a, b, v, what in checks:
        if not _find_rc(net, part, a, b, v):
            bad.append(f"нет {what}")
    led = net.by_part("LED")
    r3 = next((r for r in net.by_part("R") if n["3"] in _two(net, r)[0] and same_value(net.comps[r]["value"], 470)), None)
    if not led or not r3:
        bad.append("нет цепочки 470 Ом → светодиод от вывода 3")
    else:
        ln = net.between(led[0])
        other = (_two(net, r3)[0] - {n["3"]}).pop() if len(_two(net, r3)[0]) == 2 else None
        if ln.get("2") != other or ln.get("1") != gnd:
            bad.append("светодиод включён не так: анод (2) к R 470 Ом, катод (1) к GND")
    j = net.by_part("Conn_01x02")
    if not j or _two(net, j[0])[0] != {vcc, gnd}:
        bad.append("разъём J1 не на +9V и GND")
    return (False, "; ".join(bad)) if bad else (True, "все соединения как в схеме проекта 1")


def b_values(prj):
    need_sch(prj)
    net = prj.net()
    bad = []
    for part, defaults in (("R", ("R",)), ("C", ("C",)), ("C_Polarized", ("C_Polarized", "C"))):
        for r in net.by_part(part):
            v = net.comps[r]["value"]
            if v in defaults or parse_value(v) is None:
                bad.append(f"{r} = «{v}»")
    return (False, "нет номинала: " + ", ".join(bad)) if bad else (True, "у всех R и C номиналы")


def _c3(prj):
    net = prj.net()
    u = _u1(net)
    vcc, gnd = net.net_of(u, "8"), net.net_of(u, "1")
    c3 = _find_rc(net, "C", vcc, gnd, 100e-9)
    if not c3:
        raise Need("в схеме нет конденсатора 100 нФ между +9V и GND")
    return u, c3, vcc, gnd


def b_decoupling(limit=5.0):
    def f(prj):
        need_pcb(prj)
        need_sch(prj)
        u, c3, vcc, gnd = _c3(prj)
        b = prj.board()
        p8, p1 = b.pad(u, "8"), b.pad(u, "1")
        cp = [p for p in (b.fp(c3) or {"pads": []})["pads"]]
        if not p8 or not cp:
            return None, f"{u} или {c3} ещё нет на плате"
        cv = [p for p in cp if p["net"] == p8["net"]] or cp
        cg = [p for p in cp if p["net"] == p1["net"]] or cp
        d8 = min(dist(p["pos"], p8["pos"]) for p in cv)
        d1 = min(dist(p["pos"], p1["pos"]) for p in cg)
        msg = f"{c3}: до вывода 8 — {d8:.1f} мм, до вывода 1 — {d1:.1f} мм"
        return (d8 <= limit and d1 <= limit), msg + ("" if d8 <= limit and d1 <= limit else f" (нужно ≤ {limit:g})")
    return f


def b_power_tracks(prj):
    need_pcb(prj)
    b = prj.board()
    nets = {t["net"] for t in b.tracks if "9V" in t["net"] or t["net"].upper().endswith("GND")}
    return c_track_min(0.8, nets or {"+9V", "GND"}, "дорожки +9V и GND")(prj)


def b_silk(prj):
    need_pcb(prj)
    texts = [t for t in prj.board().texts if "SilkS" in t["layer"]]
    joined = " | ".join(t["text"] for t in texts)
    bad = []
    if "blinky555" not in joined.lower():
        bad.append("нет надписи blinky555")
    if not re.search(r"rev|\$\{REVISION\}", joined, re.I):
        bad.append("нет ревизии (rev A или ${REVISION})")
    if not re.search(r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{2,4}|\$\{(ISSUE_DATE|CURRENT_DATE)\}", joined):
        bad.append("нет даты")
    small = [t for t in texts if t["height"] and t["height"] < 1.0 - 1e-6]
    if small:
        bad.append(f"надписи ниже 1 мм: {', '.join(t['text'] for t in small[:3])}")
    return (False, "; ".join(bad)) if bad else (True, "шелкография: название, ревизия, дата, высота от 1 мм")


def b_keepout(prj):
    need_pcb(prj)
    ks = [z for z in prj.board().zones if z["keepout"]]
    good = [z for z in ks if z["keepout"].get("tracks") == "not_allowed" and
            z["keepout"].get("copperpour") == "not_allowed"]
    if not good:
        return False, "нет области запрета (Rule Area) с запретом дорожек и заливки" if not ks else \
            "область запрета есть, но в ней не запрещены дорожки и заливка"
    hs = holes(prj.board())
    near = [h for h in hs for z in good if z["pts"] and _inside(h["pos"], z["pts"])]
    return (True, "область запрета вокруг крепёжного отверстия") if near else \
        (False, "область запрета есть, но ни одно крепёжное отверстие не внутри неё")


def _inside(p, poly):
    x, y = p
    ins = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            ins = not ins
    return ins


BLINKY = [
    {"project": "blinky555", "lesson": "2", "title": "Схема: символы, провода, метки, ERC", "tasks": [
        {"key": "А", "title": "Мигалка", "required": True, "checks": [
            C("Все символы проекта 1", c_parts({"NE555P": 1, "R": 3, "C": 2, "C_Polarized": 1, "LED": 1,
                                                "Conn_01x02": 1}),
              "A: Timer:NE555P, Device:R ×3, Device:C ×2, Device:C_Polarized, Device:LED, Connector_Generic:Conn_01x02."),
            C("Соединения как в схеме проекта 1", b_topology,
              "Сверьте с рисунком проекта 1; метки L: OUT на выводе 3, THR на выводах 2 и 6."),
            C("У всех R и C номиналы", b_values, "E на детали → Value: 1k, 15k, 470, 47u, 10n, 100n."),
            C("Нет обозначений с «?»", c_annotated, "Инструменты → Обозначить компоненты (Tools → Annotate Schematic)."),
            C("ERC: 0 ошибок и 0 предупреждений", c_erc(True), "Проверка → Проверка электрических правил (Inspect → Electrical Rules Checker); PWR_FLAG на +9V и GND."),
        ]}],
     "manual": ["Б. Запишите три сообщения ERC и их причины.", "В. Назовите путь и все детали на нём."]},
    {"project": "blinky555", "lesson": "3", "title": "Посадочные места и библиотеки", "tasks": [
        {"key": "А", "title": "Назначить и проверить", "required": True, "checks": [
            C("Посадочные места по таблице проекта 1", c_footprints(B_TABLE, alt={"Conn_01x02": "blinky:*"}),
              "«Назначить посад. места» (Assign Footprints); сверьте шаг выводов с техническим описанием."),
        ]},
        {"key": "В", "title": "Своя библиотека", "required": False, "checks": [
            C("J1 — посадочное место из проектной библиотеки blinky", lambda p: _own_lib(p),
              "Редактор посадочных мест → Файл → Создать библиотеку → Проект (Footprint Editor → File → New Library → Project), имя blinky; сохраните посадочное место и назначьте J1."),
        ]}],
     "manual": ["А. Шаг выводов сверен с техническим описанием, 3D полный (Alt+3).",
                "Б. Расшифруйте четыре имени посадочных мест."]},
    {"project": "blinky555", "lesson": "4", "title": "Новая плата: контур, слои, правила изготовителя", "tasks": [
        {"key": "А", "title": "Правила под свой завод", "required": True, "checks": [
            C("«Ограничения» (Constraints) изменены под завод", c_constraints, "Файл → Параметры платы → Ограничения (File → Board Setup → Constraints): числа с сайта завода."),
            C("Default: 0.3 мм, зазор 0.2 мм", c_netclass("Default", 0.3, 0.2), "Файл → Параметры платы → Классы цепей (File → Board Setup → Net Classes)."),
            C("Класс POWER: 0.8 мм", c_netclass("POWER", 0.8), "Классы цепей (Net Classes): + → POWER, ширина 0.8 мм."),
            C("+9V и GND в классе POWER", c_class_nets("POWER", ["+9V", "GND"]),
              "Внизу окна «Классы цепей» (Net Classes): шаблоны +9V и GND → POWER."),
            C("Предустановленные размеры (Pre-defined Sizes): дорожки 0,3; 0,5; 0,8 мм; переход 0,6/0,3 мм", c_sizes([0.3, 0.5, 0.8], [(0.6, 0.3)]),
              "Файл → Параметры платы → Предустановленные размеры (File → Board Setup → Pre-defined Sizes)."),
        ]},
        {"key": "Б", "title": "Контур и крепёж", "required": True, "checks": [
            C("Контур 50 × 35 мм, замкнут", c_outline(50, 35), "Edge.Cuts, прямоугольник 50 × 35 мм."),
            C("Два отверстия M3 не ближе 1 мм к краю", c_holes(2, 1.0),
              "В схему Mechanical:MountingHole ×2, посадочное место MountingHole_3.2mm_M3, F8; на плате — в 4 мм от краёв."),
        ]}],
     "manual": ["А. Каждое число в окне «Ограничения» (Constraints) подтверждено строкой с сайта завода."]},
    {"project": "blinky555", "lesson": "5", "title": "Расстановка деталей", "tasks": [
        {"key": "А", "title": "Мигалка", "required": True, "checks": [
            C("Дворы деталей (courtyard) не перекрываются", c_drc_no({"courtyards_overlap"}, "перекрытий дворов деталей"),
              "Раздвиньте детали; в DRC не должно быть сообщений «Перекрытие областей установки посад. мест» (Courtyards overlap)."),
            C("C3 (100 нФ) не дальше 5 мм от выводов 8 и 1", b_decoupling(5.0),
              "Поставьте C3 вплотную к выводам 8 и 1 NE555; измерьте Ctrl+Shift+M."),
        ]}],
     "manual": ["А. Резинки почти не пересекаются; электролит не упирается в разъём (3D)."]},
    {"project": "blinky555", "lesson": "6", "title": "Трассировка (проект 1, шаг 6)", "tasks": [
        {"key": "А", "title": "Дорожки мигалки", "required": True, "checks": [
            C("Неразведённых соединений: 0", c_unrouted(), "Разведите всё: счётчик «Не разведено» (Unrouted) = 0."),
            C("Дорожки +9V и GND не тоньше 0.8 мм", b_power_tracks,
              "Класс POWER (урок 4): ширина берётся из класса, готовую дорожку — E → ширина."),
            C("DRC: 0 ошибок", c_drc_errors(), "Проверка → Проверка правил проектирования (Inspect → Design Rules Checker)."),
        ]}],
     "manual": []},
    {"project": "blinky555", "lesson": "7", "title": "Полигоны и земля", "tasks": [
        {"key": "А", "title": "Земля для мигалки", "required": True, "checks": [
            C("Полигон GND на B.Cu", c_zone("GND", "B.Cu", filled_in_file=False),
              "Слой B.Cu, Ctrl+Shift+Z, цепь GND, обвести плату, B."),
            C("Земля на B.Cu одним куском", c_zone_one_piece("GND", "B.Cu"),
              "Скройте верхний слой; дорожки, режущие землю, перенесите наверх или сократите нырок."),
            C("Все площадки GND подключены", c_unrouted("GND"), "Проверьте подключение площадок к заливке."),
            C("Нет неполных термобарьеров", c_drc_no({"starved_thermal"}, "неполных термобарьеров"),
              "Отодвиньте мешающую дорожку от площадки или увеличьте ширину спиц."),
        ]},
        {"key": "В", "title": "Запретная область", "required": False, "checks": [
            C("Область запрета (Rule Area) вокруг крепёжного отверстия", b_keepout,
              "Разместить → Область запрета (Place → Rule Area); запретите дорожки и заливку; B."),
            C("DRC: 0 ошибок", c_drc_errors(), "DRC после B."),
        ]}],
     "manual": ["Б. Объясните, почему после B ошибки исчезли."]},
    {"project": "blinky555", "lesson": "8", "title": "DRC, шелкография и файлы для изготовителя", "tasks": [
        {"key": "А", "title": "Довести мигалку", "required": True, "checks": [
            C("DRC: 0 ошибок и 0 предупреждений", c_drc_errors(warnings_too=True), "DRC с обоими флажками."),
            C("Неразведённых: 0", c_unrouted(), "Счётчик «Не разведено» (Unrouted) = 0."),
            C("Расхождений со схемой: 0", c_parity, "Сохраните схему, F8 → «Обновить плату» (Update PCB)."),
            C("Шелкография: blinky555, ревизия, дата, высота от 1 мм", b_silk,
              "Текст на F.Silkscreen: blinky555, rev A (или ${REVISION}), дата (или ${ISSUE_DATE})."),
            C("9 Gerber и 2 файла сверловки в папке gerber",
              c_gerbers(need=("F_Cu", "B_Cu", "F_Mask", "B_Mask", "Edge_Cuts"), n_min=9, drills=2),
              "Файл → Чертить (File → Plot): 9 слоёв, папка gerber; затем «Сформировать файлы сверловки» (Generate Drill Files)."),
            C("Архив zip для завода", c_zip(), "Упакуйте содержимое папки gerber в zip."),
        ]}],
     "manual": ["А. На сайте завода плата выглядит как в KiCad, размеры совпали.",
                "Б. Запишите оба сообщения о расхождении со схемой."]},
]


def _own_lib(prj):
    need_sch(prj)
    net = prj.net()
    j = net.by_part("Conn_01x02")
    if not j:
        return False, "в схеме нет разъёма Conn_01x02"
    fp = net.comps[j[0]]["footprint"]
    lib, _, name = fp.partition(":")
    if lib != "blinky":
        return False, f"{j[0]} — {fp or 'без посадочного места'}, а нужно blinky:…"
    table = prj.folder / "fp-lib-table"
    if not table.exists() or "blinky" not in table.read_text(encoding="utf-8"):
        return False, "библиотеки blinky нет в таблице библиотек проекта (fp-lib-table)"
    if not (prj.folder / "blinky.pretty" / f"{name}.kicad_mod").exists():
        return False, f"файла blinky.pretty/{name}.kicad_mod нет в папке проекта"
    if "Drill" not in name:
        return False, f"имя {name} не по KLC: укажите изменённое отверстие, например …_Drill1.5mm"
    return True, f"{j[0]} — {fp}"


# --- копия pic_programmer (уроки 5 и 6) ---------------------------------------------------

def _pic_ref():
    return Board(sexpr.load(demos_dir() / "pic_programmer" / "pic_programmer.kicad_pcb"))


def pic_new_cap(prj):
    need_pcb(prj)
    need_sch(prj)
    ref = {f["ref"] for f in _pic_ref().fps}
    b = prj.board()
    u2 = b.pad("U2", "14")
    if not u2:
        return False, "на плате нет вывода 14 U2"
    new = [f for f in b.fps if f["ref"] not in ref and f["ref"].startswith("C")]
    if not new:
        return False, "нового конденсатора на плате нет"
    best = None
    for f in new:
        nets = {p["net"] for p in f["pads"]}
        if u2["net"] in nets and any("GND" in n.upper() for n in nets):
            d = min(dist(p["pos"], u2["pos"]) for p in f["pads"] if p["net"] == u2["net"])
            best = (f["ref"], d) if best is None or d < best[1] else best
    if not best:
        return False, f"новый конденсатор не подключён между питанием U2 ({u2['net']}) и GND"
    if best[0] not in prj.net().comps:
        return False, f"{best[0]} есть на плате, но не в схеме: сначала схема, затем F8"
    return (best[1] <= 5.0), f"{best[0]}: до вывода 14 U2 — {best[1]:.1f} мм" + ("" if best[1] <= 5 else " (нужно ≤ 5)")


def pic_vias(net, limit):
    def f(prj):
        need_pcb(prj)
        b = prj.board()
        if not any(t["net"] == net for t in b.tracks):
            return False, f"дорожек цепи {net} нет"
        n = sum(1 for v in b.vias if v["net"] == net)
        return (n <= limit), f"переходов на {net}: {n}" + ("" if n <= limit else f" (у автора 3, допустимо {limit})")
    return f


PIC = [
    {"project": "pic_programmer", "lesson": "5", "title": "Расстановка: исправить чужое (копия pic_programmer)",
     "tasks": [{"key": "В", "title": "Исправить чужое", "required": True, "checks": [
         C("Новый конденсатор у вывода 14 U2 (≤ 5 мм), в схеме и на плате", pic_new_cap,
           "Сначала в схему Device:C 100 нФ между питанием U2 и GND, затем F8, поставьте у вывода 14."),
         C("Плата совпадает со схемой", c_parity, "Сохраните схему, F8 → «Обновить плату» (Update PCB)."),
     ]}],
     "manual": ["Б. Резинки узла U4 не длиннее авторских; объясните два решения."]},
    {"project": "pic_programmer", "lesson": "6", "title": "Трассировка: разминка (копия pic_programmer)",
     "tasks": [{"key": "А", "title": "Разминка", "required": True, "checks": [
         C("Цепь /CLOCK-RB6 разведена", c_unrouted("/CLOCK-RB6"), "Разведите цепь заново (X), счётчик «Не разведено» (Unrouted)."),
         C("Неразведённых соединений: 0", c_unrouted(), "Счётчик «Не разведено» (Unrouted) внизу слева = 0."),
         C("Переходов на /CLOCK-RB6 не больше 4", pic_vias("/CLOCK-RB6", 4),
           "Меньше смен слоя: попробуйте режимы «Расталкивать» (Shove) и «Обходить препятствия» (Walk Around)."),
         C("DRC: 0 ошибок", c_drc_errors(), "Проверка → Проверка правил проектирования (Inspect → Design Rules Checker)."),
     ]}],
     "manual": ["А. Сравните режимы «Расталкивать» (Shove) и «Обходить препятствия» (Walk Around); запишите число переходов."]},
]

from .lessons_part2 import PART2  # noqa: E402  (уроки 9–14, проекты 2–4; берёт помощников выше)
from .lessons_part3 import PART3  # noqa: E402  (уроки 15–20, проекты 5–7)
from .lessons_part4 import PART4  # noqa: E402  (уроки 21–39)

LESSONS = [U04] + BLINKY + PIC + PART2 + PART3 + PART4
ru_lessons(LESSONS)  # числа в текстах — с десятичной запятой, как в курсе (rutext.py)
PROJECTS = list(dict.fromkeys(L["project"] for L in LESSONS if L["project"] != "pic_programmer"))


def lessons_for(board_path):
    p = Path(board_path).resolve()
    name = p.stem
    try:  # сами демо-проекты не трогаем: уроки делаются на копиях
        if p.parent.is_relative_to(demos_dir().resolve()):
            return []
    except (OSError, ValueError):
        pass
    return [L for L in LESSONS if L["project"] == name]


def lesson_key(L):
    """Ключ урока в прогрессе: один номер урока бывает у разных проектов (урок 5 — мигалка и pic)."""
    return f"{L['project']}/{L['lesson']}"


def is_lesson_project(board_path):
    return bool(lessons_for(board_path))


# --- проверка -----------------------------------------------------------------------------

def run_check(fn, prj):
    try:
        ok, detail = fn(prj)
    except Need as exc:
        return None, f"пока нельзя проверить: {exc}"
    except Exception as exc:  # проверка не должна падать из-за файлов ученика
        return False, f"не удалось проверить: {exc}"
    return ok, detail


def check(board_path, snapshot=None, record=True):
    """Проверить все уроки проекта. Возвращает JSON-совместимый словарь."""
    lessons = lessons_for(board_path)
    if not lessons:
        return {"ok": False, "error": "Этот проект не из уроков курса. Автопроверка знает проекты "
                                      + ", ".join(PROJECTS) + " и копию pic_programmer."}
    from .progress import load_progress, save_progress
    before = load_progress().get("lessons") or {}
    prj = Project(board_path, snapshot)
    out = []
    try:
        for L in lessons:
            tasks = []
            for t in L["tasks"]:
                res = []
                for c in t["checks"]:
                    ok, detail = run_check(c["fn"], prj)
                    res.append({"text": c["text"], "ok": ok, "detail": ru(detail), "how": c["how"]})
                tasks.append({"key": t["key"], "title": t["title"], "required": t["required"],
                              "passed": all(r["ok"] for r in res), "checks": res})
            passed = all(t["passed"] for t in tasks if t["required"])
            started = any(r["ok"] for t in tasks for r in t["checks"])
            earlier = bool((before.get(lesson_key(L)) or {}).get("passed"))
            out.append({"lesson": L["lesson"], "key": lesson_key(L), "title": L["title"], "passed": passed,
                        "earlier": earlier and not passed, "started": started,
                        "tasks": tasks, "manual": L.get("manual", [])})
    finally:
        prj.close()
    # урок, зачтённый раньше, не становится текущим снова: на копии pic_programmer поздние
    # уроки меняют то, что проверяли ранние (урок 9 переносит CLOCK-RB6 и добавляет переходы)
    current = next((x for x in out if not x["passed"] and not x["earlier"]), None)
    res = {"ok": True, "kind": "lessons", "project": prj.name, "path": str(prj.pcb_path), "lessons": out,
           "current": current["lesson"] if current else None, "passed": current is None}
    if record:
        p = load_progress()
        rec = p.setdefault("lessons", {})
        for x in out:
            e = rec.setdefault(x["key"], {"attempts": 0})
            e["attempts"] += 1
            e["passed"] = e.get("passed", False) or x["passed"]
            e["project"] = str(prj.pcb_path)
        save_progress(p)
    return res


def hint(res):
    """Подсказка: первый невыполненный обязательный критерий текущего урока."""
    for L in res["lessons"]:
        if L["passed"] or L.get("earlier"):
            continue
        for t in L["tasks"]:
            if not t["required"]:
                continue
            for c in t["checks"]:
                if c["ok"] is not True:
                    return {"ok": True, "lesson": L["lesson"],
                            "texts": [(L["title"].split(".")[0] if L["lesson"].startswith("П") else
                                       f"Урок {L['lesson']}") + f", задание {t['key']}: {c['text']}.", c["detail"],
                                      "Как: " + c["how"]], "select": None}
    return {"ok": True, "texts": ["Все обязательные задания уроков этого проекта выполнены."], "select": None}
