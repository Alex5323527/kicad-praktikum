"""Чтение платы, DRC через kicad-cli, точный счёт неразведённых соединений."""
import json
import math
import os
import re
import subprocess
import tempfile
from collections import Counter

import pcbnew

from .paths import kicad_cli

NM = 1_000_000  # нм в мм
_NET_RE = re.compile(r"\[([^\]]+)\]")


def mm(v: float) -> int:
    return int(round(v * NM))


def to_mm(v: int) -> float:
    return v / NM


def _healthy(board):
    return hasattr(board, "GetFootprints") and hasattr(board, "BuildConnectivity")


_KEEP = []  # платы не освобождаются до конца процесса: SWIG KiCad падает на «висячих» объектах


def load(path):
    """LoadBoard с обходом «обезвоживания» SWIG (иногда возвращается голый SwigPyObject)."""
    global pcbnew
    board = pcbnew.LoadBoard(str(path))
    if _healthy(board):
        _KEEP.append(board)
        return board
    import importlib
    pcbnew = importlib.reload(pcbnew)
    board = pcbnew.LoadBoard(str(path))
    if not _healthy(board):
        raise RuntimeError("pcbnew вернул повреждённый объект платы; перезапустите проверку")
    _KEEP.append(board)
    return board


def save(board, path):
    pcbnew.SaveBoard(str(path), board)


def drc(path) -> dict:
    """DRC kicad-cli (с перезаливкой зон). Ошибки и предупреждения по типам + сами записи."""
    fd, out = tempfile.mkstemp(suffix="_drc.json")
    os.close(fd)
    try:
        base = [str(kicad_cli()), "pcb", "drc", "--format", "json", "--severity-all", "-o", out]
        for extra in (["--refill-zones"], []):
            subprocess.run(base + extra + [str(path)], capture_output=True, text=True,
                           timeout=600, stdin=subprocess.DEVNULL)
            if os.path.getsize(out) > 0:
                break
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
    items = []
    for v in data.get("violations") or []:
        items.append({
            "type": v.get("type", "?"),
            "severity": v.get("severity", "?"),
            "description": v.get("description", ""),
            "items": [i.get("description", "") for i in v.get("items") or []],
            "pos": _first_pos(v),
        })
    return {
        "errors": dict(Counter(i["type"] for i in items if i["severity"] == "error")),
        "warnings": dict(Counter(i["type"] for i in items if i["severity"] == "warning")),
        "items": items,
    }


def _first_pos(v):
    items = v.get("items") or []
    pos = (items[0].get("pos") or {}) if items else {}
    return [pos.get("x"), pos.get("y")] if pos else None


def unconnected(board) -> int:
    """Неразведённые соединения по связности pcbnew (DRC kicad-cli обрезает список на 499)."""
    filler = None
    try:
        filler = pcbnew.ZONE_FILLER(board)
        filler.Fill(board.Zones())
    except Exception:
        pass
    board.BuildConnectivity()
    del filler
    return int(board.GetConnectivity().GetUnconnectedCount(False))


# --- геометрия -----------------------------------------------------------------

def pt(v):
    return (v.x, v.y)


def dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def seg_point_dist(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return dist(p, a)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return dist(p, (ax + t * dx, ay + t * dy))


def board_bbox(board):
    bb = board.GetBoardEdgesBoundingBox()
    return bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()


def fp_bbox(fp):
    """Габарит посадочного места по courtyard (или по всему посадочному месту)."""
    try:
        bb = fp.GetCourtyard(pcbnew.F_CrtYd if not fp.IsFlipped() else pcbnew.B_CrtYd).BBox()
        if bb.GetWidth() > 0:
            return bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()
    except Exception:
        pass
    bb = fp.GetBoundingBox(False)
    return bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()


def width(item) -> int:
    """Ширина дорожки или диаметр перехода. У PCB_VIA в KiCad 10 ширина — по слоям:
    GetWidth() без слоя вызывает отладочное окно wxWidgets, поэтому берём внешний слой."""
    if item.GetClass() == "PCB_VIA":
        return item.GetFrontWidth()
    return item.GetWidth()


def tracks_of(board, net=None, cls=("PCB_TRACK", "PCB_ARC")):
    return [t for t in board.GetTracks()
            if t.GetClass() in cls and (net is None or t.GetNetname() == net)]


def free_point(board, rng, clearance_mm=2.5, margin_mm=4.0, tries=4000):
    """Случайная точка внутри платы вдали от деталей, дорожек и переходов."""
    x0, y0, x1, y1 = board_bbox(board)
    m = mm(margin_mm)
    c = mm(clearance_mm)
    boxes = [fp_bbox(f) for f in board.GetFootprints()]
    segs = [(pt(t.GetStart()), pt(t.GetEnd()), width(t)) for t in board.GetTracks()]
    for _ in range(tries):
        p = (rng.randint(x0 + m, x1 - m), rng.randint(y0 + m, y1 - m))
        if any(b[0] - c < p[0] < b[2] + c and b[1] - c < p[1] < b[3] + c for b in boxes):
            continue
        if any(seg_point_dist(p, a, b) < c + w / 2 for a, b, w in segs):
            continue
        return p
    return None


def net_info(board, name):
    return board.FindNet(name)


def ground_net_names(board):
    # Имена цепей — по площадкам и дорожкам: board.GetNetsByName() в KiCad 10 иногда
    # возвращает «сырой» SwigPyObject без методов.
    names = {p.GetNetname() for f in board.GetFootprints() for p in f.Pads() if p.GetNetname()}
    names |= {t.GetNetname() for t in board.GetTracks() if t.GetNetname()}
    g = [n for n in names if re.search(r"(^|[/_-])(A|D|P)?GND\d*$|^GND|^VSS|^0V$", n, re.I)]
    return g
