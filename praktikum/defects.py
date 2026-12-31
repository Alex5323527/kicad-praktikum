"""Каталог учебных ошибок: каждая умеет внести себя в плату и проверить, исправлена ли.

Запись ошибки (record) — JSON: тип, затронутые цепи/детали, координаты (мм).
Проверка смотрит на РЕЗУЛЬТАТ, а не на способ исправления: ученик может
исправить по-своему, лишь бы проблема ушла и не появилось новых.

Поле lesson — номер урока курса «Печатные платы в KiCad 10».
"""
import math
import re

from . import kicad
from .boardio import (dist, fp_bbox, free_point, ground_net_names, mm, pt, seg_point_dist,
                      to_mm, tracks_of, width)

REGISTRY = {}

# Имена цепей питания: VCC, VDD, +5V, +3V3, VIN, VBUS, PWR, POWER, V+ и т. п.
POWER_RE = re.compile(r"(^|[/_-])(VCC|VDD|VIN|VBUS|VBAT|PWR|POWER|V\+|\+\d+V\d*|\+?\d+V\d*)($|[_-])", re.I)


def register(cls):
    REGISTRY[cls.id] = cls()
    return cls


def _xy(p):
    return [round(to_mm(p[0]), 2), round(to_mm(p[1]), 2)]


def _drc_more(check, key, types):
    """Сколько записей DRC указанных типов сверх эталона."""
    cur = check["drc"][key]
    ref = check["ref"][key]
    return sum(max(0, cur.get(t, 0) - ref.get(t, 0)) for t in types)


class Defect:
    id = ""
    title = ""            # короткое название типа (для задания)
    lesson = 0
    why = ""              # почему это плохо
    hints = ("", "", "")  # 1 — общий намёк, 2 — где, 3 — как исправить
    engineering = False   # DRC эту ошибку не видит (нужно понимание)

    def inject(self, board, rng, ctx):
        raise NotImplementedError

    def verify(self, board, check, rec):
        raise NotImplementedError

    def where(self, rec):
        return {"refs": rec.get("refs", []), "pos": rec.get("pos")}


@register
class Unrouted(Defect):
    id = "unrouted"
    title = "неразведённое соединение"
    lesson = 6
    why = "Цепь разорвана: схема на плате не соберётся электрически, устройство не заработает."
    hints = ("Посмотрите счётчик «Не разведено» (Unrouted) в строке состояния и тонкие «резинки» (ratsnest).",
             "Разрыв в цепи {net} около точки {pos} мм (рядом детали {refs}).",
             "Проложите дорожку (X) между концами разрыва той же шириной, что и соседние участки.")

    def inject(self, board, rng, ctx):
        zone_nets = {z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}
        cands = [t for t in tracks_of(board, cls=("PCB_TRACK",))
                 if t.GetNetname() and t.GetNetname() not in zone_nets and t.GetLength() > mm(2)]
        if not cands:
            return None
        t = rng.choice(cands)
        mid = ((t.GetStart().x + t.GetEnd().x) // 2, (t.GetStart().y + t.GetEnd().y) // 2)
        ends = (pt(t.GetStart()), pt(t.GetEnd()))
        refs = sorted({p.GetParentFootprint().GetReference() for f in board.GetFootprints() for p in f.Pads()
                       if p.GetNetname() == t.GetNetname()
                       and min(dist(pt(p.GetPosition()), e) for e in ends) < mm(15)})[:4]
        rec = {"net": t.GetNetname(), "pos": _xy(mid), "width_mm": round(to_mm(t.GetWidth()), 3), "refs": refs}
        board.Remove(t)
        return rec

    def verify(self, board, check, rec):
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, f"Остались неразведённые соединения: {check['unconnected']}."
        return True, "Все соединения разведены."


@register
class DanglingTrack(Defect):
    id = "dangling_track"
    title = "висящая дорожка"
    lesson = 8
    why = "Обрывок дорожки, который никуда не ведёт: это антенна для помех и признак незаконченной правки."
    hints = ("DRC выдаёт предупреждение «Дорожка имеет не подключённый край» (Track has unconnected end).",
             "Обрывок цепи {net} около {pos} мм.",
             "Выделите обрывок и удалите (Del), не задев рабочую часть цепи.")

    def inject(self, board, rng, ctx):
        pads = [p for f in board.GetFootprints() for p in f.Pads()
                if p.GetNetname() and p.IsOnLayer(kicad.F_Cu)]
        rng.shuffle(pads)
        for p in pads[:60]:
            c = pt(p.GetPosition())
            for ang in rng.sample(range(0, 360, 45), 8):
                L = mm(rng.uniform(2.5, 4.0))
                e = (int(c[0] + L * math.cos(math.radians(ang))), int(c[1] + L * math.sin(math.radians(ang))))
                if not _free_segment(board, c, e, p):
                    continue
                kicad.new_track(board, c, e, mm(0.3), kicad.F_Cu, p.GetNet())
                return {"net": p.GetNetname(), "pos": _xy(e), "refs": [p.GetParentFootprint().GetReference()]}
        return None

    def verify(self, board, check, rec):
        n = _drc_more(check, "warnings", ("track_dangling",)) + _drc_more(check, "errors", ("track_dangling",))
        return (n == 0, "Висящих дорожек нет." if n == 0 else f"Висящих дорожек сверх эталона: {n}.")


@register
class DanglingVia(Defect):
    id = "dangling_via"
    title = "висящий переход"
    lesson = 8
    why = "Переход, ни к чему не подключённый: лишнее отверстие и признак брошенной правки."
    hints = ("DRC: «Перех. отв. не подключено или подключено к одному слою» (Via is not connected or connected on only one layer).",
             "Переход цепи {net} около {pos} мм.",
             "Удалите переход (Del) или подключите его, если он нужен.")

    def inject(self, board, rng, ctx):
        p = free_point(board, rng, clearance_mm=1.5)
        nets = [t.GetNet() for t in tracks_of(board) if t.GetNetname()]
        if not p or not nets:
            return None
        n = rng.choice(nets)
        kicad.new_via(board, p, mm(0.4), mm(0.8), n)
        return {"net": n.GetNetname(), "pos": _xy(p)}

    def verify(self, board, check, rec):
        n = _drc_more(check, "warnings", ("via_dangling",)) + _drc_more(check, "errors", ("via_dangling",))
        return (n == 0, "Висящих переходов нет." if n == 0 else f"Висящих переходов сверх эталона: {n}.")


@register
class Clearance(Defect):
    id = "clearance"
    title = "нарушение зазора"
    lesson = 4
    why = "Медь разных цепей ближе допустимого: изготовитель может не вытравить зазор, будет замыкание."
    hints = ("DRC: «Нарушение зазора» (Clearance violation). Подсветите цепь (`) и посмотрите, к чему она прижалась.",
             "Слишком широкий участок цепи {net} около {pos} мм.",
             "Верните участку нормальную ширину (свойства дорожки, E) или отведите дорожку (D).")

    def inject(self, board, rng, ctx):
        cands = [t for t in tracks_of(board, cls=("PCB_TRACK",)) if t.GetNetname() and t.GetLength() > mm(3)]
        rng.shuffle(cands)
        pads = [(p, pt(p.GetPosition())) for f in board.GetFootprints() for p in f.Pads()]
        for t in cands[:80]:
            a, b = pt(t.GetStart()), pt(t.GetEnd())
            near = [seg_point_dist(c, a, b) - max(p.GetSize().x, p.GetSize().y) / 2
                    for p, c in pads if p.GetNetname() != t.GetNetname() and p.IsOnLayer(t.GetLayer())]
            near = [d for d in near if d > 0]
            if not near or min(near) > mm(1.5):
                continue
            new_w = int(2 * min(near) + t.GetWidth() * 0.2)
            if new_w <= t.GetWidth():
                continue
            rec = {"net": t.GetNetname(), "pos": _xy(((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)),
                   "width_mm": round(to_mm(t.GetWidth()), 3)}
            t.SetWidth(new_w)
            return rec
        return None

    def verify(self, board, check, rec):
        n = _drc_more(check, "errors", ("clearance", "shorting_items"))
        return (n == 0, "Нарушений зазора нет." if n == 0 else f"Нарушений зазора сверх эталона: {n}.")


@register
class SilkOnPad(Defect):
    id = "silk_on_pad"
    title = "шелкография на площадке"
    lesson = 8
    why = "Надпись на площадке не напечатается (завод её обрежет) или помешает пайке; обозначение станет нечитаемым."
    hints = ("DRC: предупреждение о шелкографии поверх меди/маски.",
             "Обозначение {refs} лежит на площадке.",
             "Сдвиньте надпись (выделить текст, M) на свободное место рядом с деталью.")

    def inject(self, board, rng, ctx):
        fps = [f for f in board.GetFootprints() if len(f.Pads()) >= 2 and f.Reference().IsVisible()
               and f.Reference().GetLayer() in (kicad.F_SilkS, kicad.B_SilkS)]
        if not fps:
            return None
        f = rng.choice(fps)
        p = rng.choice(list(f.Pads()))
        f.Reference().SetPosition(p.GetPosition())
        return {"refs": [f.GetReference()], "pos": _xy(pt(p.GetPosition()))}

    def verify(self, board, check, rec):
        types = ("silk_over_copper", "silk_edge_clearance", "silk_overlap", "text_on_edge_cuts")
        n = _drc_more(check, "warnings", types) + _drc_more(check, "errors", types)
        return (n == 0, "Шелкография не лежит на площадках." if n == 0
                else f"Замечаний к шелкографии сверх эталона: {n}.")


@register
class ZoneMissing(Defect):
    id = "zone_missing"
    title = "пропал полигон земли"
    lesson = 7
    why = "Без полигона выводы земли не соединены, а у обратных токов нет короткого пути."
    hints = ("Неразведённых стало много, и все в одной цепи — земле.",
             "Нет зоны меди цепи {net} на слое {layer}.",
             "Нарисуйте зону (Ctrl+Shift+Z) цепи {net} на слое {layer} по контуру платы и залейте (B).")

    def inject(self, board, rng, ctx):
        zones = [z for z in board.Zones() if not z.GetIsRuleArea() and z.GetNetname()]
        if not zones:
            return None
        z = max(zones, key=lambda z: z.GetBoundingBox().GetArea())
        rec = {"net": z.GetNetname(), "layer": z.GetLayerName()}
        board.Remove(z)
        return rec

    def verify(self, board, check, rec):
        has = any(z.GetNetname() == rec["net"] and not z.GetIsRuleArea() for z in board.Zones())
        if not has:
            return False, f"Зоны цепи {rec['net']} нет."
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, "Зона есть, но выводы земли подключены не все (залейте зону: B)."
        return True, "Полигон земли на месте, всё подключено."


@register
class ThinPower(Defect):
    id = "thin_power"
    title = "тонкая силовая дорожка"
    lesson = 14
    engineering = True
    why = ("Силовая цепь сужена до сигнальной ширины: участок греется и даёт падение напряжения. "
           "DRC это не видит — ширина выше минимума завода.")
    hints = ("Подсветите самые широкие цепи платы и пройдите их целиком.",
             "Участок цепи {net} около {pos} мм уже остальной цепи ({width_mm} мм).",
             "Верните участку ширину остальной цепи ({width_mm} мм): выделите, E → ширина.")

    def inject(self, board, rng, ctx):
        by_net = {}
        for t in tracks_of(board, cls=("PCB_TRACK",)):
            if t.GetNetname():
                by_net.setdefault(t.GetNetname(), []).append(t)
        min_w = board.GetDesignSettings().m_TrackMinWidth or mm(0.2)
        wide = [(n, ts) for n, ts in by_net.items() if min(x.GetWidth() for x in ts) >= max(mm(0.5), 2 * min_w)
                and len(ts) >= 2]
        if not wide:
            return None
        # Предпочитаем цепи питания по имени; иначе — самые широкие цепи платы.
        power = [w for w in wide if POWER_RE.search(w[0])]
        if power:
            wide = power
        else:
            top = max(min(x.GetWidth() for x in ts) for _, ts in wide)
            wide = [w for w in wide if min(x.GetWidth() for x in w[1]) >= top * 0.99]
        n, ts = rng.choice(wide)
        t = rng.choice([x for x in ts if x.GetLength() > mm(2)] or ts)
        orig = min(x.GetWidth() for x in ts)
        rec = {"net": n, "pos": _xy(((t.GetStart().x + t.GetEnd().x) // 2, (t.GetStart().y + t.GetEnd().y) // 2)),
               "width_mm": round(to_mm(orig), 3)}
        t.SetWidth(max(min_w, mm(0.2)))
        return rec

    def verify(self, board, check, rec):
        ts = tracks_of(board, rec["net"], cls=("PCB_TRACK",))
        if not ts:
            return False, f"У цепи {rec['net']} нет дорожек."
        w = min(t.GetWidth() for t in ts)
        need = mm(rec["width_mm"]) * 0.8
        if w < need:
            return False, f"Самый узкий участок цепи {rec['net']}: {to_mm(w):.2f} мм (нужно ≈ {rec['width_mm']} мм)."
        return True, f"Цепь {rec['net']} везде достаточной ширины."


@register
class WrongFootprint(Defect):
    id = "wrong_footprint"
    title = "неверное посадочное место"
    lesson = 3
    why = "Посадочное место не совпадает с деталью: выводы не попадут в отверстия, деталь не встанет."
    hints = ("Дорожки подходят к площадкам «мимо», появились неразведённые и висящие концы у одной детали.",
             "Деталь {refs}: посадочное место заменено на другой корпус.",
             "Назначьте детали {refs} посадочное место «{orig_fp}» (E → Footprint или Change Footprint).")

    def inject(self, board, rng, ctx):
        import os
        from .paths import footprints_dir
        lib = os.path.join(str(footprints_dir()), "Resistor_THT.pretty")
        cands = [f for f in board.GetFootprints() if f.GetReference().startswith("R")
                 and "R_Axial_DIN0207" in f.GetFPIDAsString() and len(f.Pads()) == 2]
        if not cands or not os.path.isdir(lib):
            return None
        f = rng.choice(cands)
        orig = f.GetFPIDAsString()
        pitch = "P10.16mm" if "P7.62" in orig else "P7.62mm"
        name = f"R_Axial_DIN0207_L6.3mm_D2.5mm_{pitch}_Horizontal"
        new = kicad.load_footprint(lib, name)
        if new is None:
            return None
        new.SetPosition(f.GetPosition())
        new.SetOrientation(f.GetOrientation())
        if f.IsFlipped():
            new.Flip(new.GetPosition(), False)
        new.SetReference(f.GetReference())
        new.SetValue(f.GetValue())
        nets = {p.GetNumber(): p.GetNet() for p in f.Pads()}
        for p in new.Pads():
            if p.GetNumber() in nets:
                p.SetNet(nets[p.GetNumber()])
        rec = {"refs": [f.GetReference()], "orig_fp": orig.split(":")[-1], "pos": _xy(pt(f.GetPosition()))}
        board.Remove(f)
        board.Add(new)
        return rec

    def verify(self, board, check, rec):
        f = board.FindFootprintByReference(rec["refs"][0])
        if f is None:
            return False, f"Детали {rec['refs'][0]} нет на плате."
        cur = f.GetFPIDAsString().split(":")[-1]
        if cur != rec["orig_fp"]:
            return False, f"У {rec['refs'][0]} посадочное место «{cur}», а нужно «{rec['orig_fp']}»."
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, "Посадочное место верное, но остались неразведённые соединения."
        return True, "Посадочное место верное, всё подключено."


@register
class DecouplingFar(Defect):
    id = "decoupling_far"
    title = "развязывающий конденсатор далеко от микросхемы"
    lesson = 10
    engineering = True
    why = ("Конденсатор развязки работает, только если петля «вывод питания → конденсатор → земля» мала. "
           "Каждый миллиметр — около 1 нГн.")
    hints = ("Найдите конденсаторы между питанием и землёй и проверьте, рядом ли они со своими микросхемами.",
             "Конденсатор {refs} стоит в {dist_mm} мм от вывода {ic}.",
             "Поставьте {refs} вплотную к выводу питания {ic} (≤ {limit_mm} мм) и разведите заново.")

    def inject(self, board, rng, ctx):
        gnds = set(ground_net_names(board))
        ic_pins = {}
        for f in board.GetFootprints():
            if f.GetReference().startswith("U"):
                for p in f.Pads():
                    if p.GetNetname() and p.GetNetname() not in gnds:
                        ic_pins.setdefault(p.GetNetname(), []).append((f.GetReference(), pt(p.GetPosition())))
        cands = []
        for f in board.GetFootprints():
            ps = list(f.Pads())
            if not f.GetReference().startswith("C") or len(ps) != 2:
                continue
            g = [p for p in ps if p.GetNetname() in gnds]
            s = [p for p in ps if p.GetNetname() not in gnds and p.GetNetname() in ic_pins]
            if len(g) == 1 and len(s) == 1:
                ic, d = min(((r, dist(pt(s[0].GetPosition()), c)) for r, c in ic_pins[s[0].GetNetname()]),
                            key=lambda x: x[1])
                if d < mm(8):
                    cands.append((f, s[0], ic))
        rng.shuffle(cands)
        for f, sp, ic in cands:
            p = free_point(board, rng, clearance_mm=4.0, margin_mm=6.0)
            if not p:
                continue
            old = pt(f.GetPosition())
            if dist(p, old) < mm(15):
                continue
            # Всё нужное — ДО изменений платы: после Remove() SWIG-обёртки могут «обезвоживаться».
            ref, net = f.GetReference(), sp.GetNetname()
            pads = [pt(x.GetPosition()) for x in f.Pads()]
            spos = pt(sp.GetPosition())
            d0 = min(dist(spos, c) for r, c in ic_pins[net] if r == ic)  # как в эталоне
            dx, dy = p[0] - old[0], p[1] - old[1]
            d = min(dist((spos[0] + dx, spos[1] + dy), c) for r, c in ic_pins[net] if r == ic)
            doomed = [t for t in board.GetTracks()
                      if any(dist(pt(t.GetStart()), q) < mm(0.6) or dist(pt(t.GetEnd()), q) < mm(0.6) for q in pads)]
            for t in doomed:
                board.Remove(t)
            kicad.move(board.FindFootprintByReference(ref), p)
            return {"refs": [ref], "ic": ic, "net": net, "pos": _xy(p),
                    "dist_mm": round(to_mm(d), 1), "limit_mm": max(5.0, round(to_mm(d0) + 2.0, 1))}
        return None

    def verify(self, board, check, rec):
        f = board.FindFootprintByReference(rec["refs"][0])
        u = board.FindFootprintByReference(rec["ic"])
        if f is None or u is None:
            return False, "Деталь не найдена."
        sp = [p for p in f.Pads() if p.GetNetname() == rec["net"]]
        up = [p for p in u.Pads() if p.GetNetname() == rec["net"]]
        if not sp or not up:
            return False, "Конденсатор отключён от цепи питания."
        d = min(dist(pt(a.GetPosition()), pt(b.GetPosition())) for a in sp for b in up)
        if d > mm(rec["limit_mm"]):
            return False, f"{rec['refs'][0]} в {to_mm(d):.1f} мм от {rec['ic']} (нужно ≤ {rec['limit_mm']} мм)."
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, "Конденсатор рядом, но не всё разведено."
        if _drc_more(check, "errors", ("courtyards_overlap", "clearance")):
            return False, "Конденсатор рядом, но налез на соседей (DRC)."
        return True, f"{rec['refs'][0]} рядом с {rec['ic']} ({to_mm(d):.1f} мм), всё разведено."


@register
class GroundCut(Defect):
    id = "ground_cut"
    title = "дорожка режет земляной полигон"
    lesson = 9
    engineering = True
    why = ("Лишняя длинная дорожка на слое земли разрезает полигон: обратный ток идёт в обход, "
           "петля растёт, появляются помехи. DRC это не видит.")
    hints = ("Включите только слой полигона земли и посмотрите, что его пересекает.",
             "Лишняя дорожка цепи {net} на слое {layer} между {pos} и {pos2} мм.",
             "Удалите дублирующую дорожку: цепь {net} уже соединена другим путём.")

    def inject(self, board, rng, ctx):
        zones = [z for z in board.Zones() if not z.GetIsRuleArea() and z.GetNetname()]
        if not zones:
            return None
        z = max(zones, key=lambda z: z.GetBoundingBox().GetArea())
        layer = z.GetLayer()
        pads = {}
        for f in board.GetFootprints():
            for p in f.Pads():
                if p.GetNetname() and p.GetNetname() != z.GetNetname() and p.IsOnLayer(layer):
                    pads.setdefault(p.GetNetname(), []).append(p)
        nets = [n for n, ps in pads.items() if len(ps) >= 2]
        rng.shuffle(nets)
        for n in nets:
            ps = pads[n]
            pairs = [(a, b) for i, a in enumerate(ps) for b in ps[i + 1:]
                     if mm(12) < dist(pt(a.GetPosition()), pt(b.GetPosition())) < mm(45)]
            rng.shuffle(pairs)
            for a, b in pairs[:10]:
                s, e = pt(a.GetPosition()), pt(b.GetPosition())
                if not _free_segment(board, s, e, a, b, layer=layer):
                    continue
                kicad.new_track(board, s, e, mm(0.3), layer, a.GetNet())
                return {"net": n, "layer": board.GetLayerName(layer), "pos": _xy(s), "pos2": _xy(e),
                        "refs": [a.GetParentFootprint().GetReference(), b.GetParentFootprint().GetReference()]}
        return None

    def verify(self, board, check, rec):
        s = (mm(rec["pos"][0]), mm(rec["pos"][1]))
        e = (mm(rec["pos2"][0]), mm(rec["pos2"][1]))
        for t in tracks_of(board, rec["net"]):
            a, b = pt(t.GetStart()), pt(t.GetEnd())
            if board.GetLayerName(t.GetLayer()) != rec["layer"]:
                continue
            if (dist(a, s) < mm(0.2) and dist(b, e) < mm(0.2)) or (dist(a, e) < mm(0.2) and dist(b, s) < mm(0.2)):
                return False, f"Дублирующая дорожка цепи {rec['net']} всё ещё режет полигон."
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, "Лишняя дорожка удалена, но что-то разорвано."
        return True, "Полигон больше не разрезан лишней дорожкой."


# --- модуль 5 (с версии 2026-12-31): ошибки, которые чаще всего находят завод и монтажник ---

@register
class AnnularRing(Defect):
    id = "annular_ring"
    title = "узкое медное кольцо у перехода"
    lesson = 4
    why = ("Медное кольцо вокруг отверстия перехода (annular ring) уже, чем гарантирует завод: сверло "
           "уходит в сторону на десятые доли миллиметра, кольцо рвётся, и переход теряет связь с дорожкой.")
    hints = ("DRC сообщает о слишком узком медном кольце (Annular width) у одного перехода.",
             "Переход цепи {net} около {pos} мм: диаметр {diam_mm} мм при отверстии {drill_mm} мм.",
             "Верните переходу диаметр {orig_mm} мм, как у соседних: выделите переход, E → диаметр (Diameter).")

    def inject(self, board, rng, ctx):
        amin = max(board.GetDesignSettings().m_ViasMinAnnularWidth, mm(0.05))
        vias = [v for v in tracks_of(board, cls=("PCB_VIA",))
                if v.GetNetname() and (v.GetFrontWidth() - v.GetDrillValue()) / 2 >= amin]
        if not vias:
            return None
        v = rng.choice(vias)
        orig, drill = v.GetFrontWidth(), v.GetDrillValue()
        new = drill + int(amin * 0.6)  # кольцо 0,3 от наименьшего допустимого
        rec = {"net": v.GetNetname(), "pos": _xy(pt(v.GetPosition())), "orig_mm": round(to_mm(orig), 3),
               "diam_mm": round(to_mm(new), 3), "drill_mm": round(to_mm(drill), 3)}
        v.SetFrontWidth(new)
        return rec

    def verify(self, board, check, rec):
        n = _drc_more(check, "errors", ("annular_width",)) + _drc_more(check, "warnings", ("annular_width",))
        if n:
            return False, f"Переходов с узким медным кольцом сверх эталона: {n}."
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, "Узких колец нет, но появились неразведённые соединения (переход удалён?)."
        return True, "Медные кольца переходов достаточной ширины."


def _courtyard(f):
    """Прямоугольник двора детали или None, если двора нет."""
    try:
        bb = f.GetCourtyard(kicad.B_CrtYd if f.IsFlipped() else kicad.F_CrtYd).BBox()
    except Exception:
        return None
    if bb.GetWidth() <= 0 or bb.GetHeight() <= 0:
        return None
    return bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _overlapping(board, f):
    """Обозначения деталей той же стороны, чьи дворы пересекают двор детали f."""
    cf = _courtyard(f)
    if cf is None:
        return set()
    out = set()
    for g in board.GetFootprints():
        if g.GetReference() == f.GetReference() or g.IsFlipped() != f.IsFlipped():
            continue
        cg = _courtyard(g)
        if cg and _overlap(cf, cg):
            out.add(g.GetReference())
    return out


@register
class CourtyardOverlap(Defect):
    id = "courtyard_overlap"
    title = "деталь налезла на соседнюю"
    lesson = 5
    why = ("Дворы деталей перекрываются: детали не встанут рядом, автомат установки столкнёт их, "
           "а паяльником к выводам не подобраться.")
    hints = ("DRC: «Перекрытие областей установки посад. мест» (Courtyards overlap).",
             "Деталь {refs} сдвинута на {other} около {pos} мм; её дорожки удалены.",
             "Верните {refs} на свободное место (M) — например, туда, где она стояла ({pos_orig} мм), "
             "и разведите её выводы заново.")

    def inject(self, board, rng, ctx):
        fps = list(board.GetFootprints())
        small = [f for f in fps if re.match(r"(R|C|L|D|FB)\d", f.GetReference()) and 2 <= len(f.Pads()) <= 3
                 and _courtyard(f) and not _overlapping(board, f)]
        rng.shuffle(small)
        for f in small[:40]:
            cf = _courtyard(f)
            fc = ((cf[0] + cf[2]) / 2, (cf[1] + cf[3]) / 2)
            near = [(g, _courtyard(g)) for g in fps if g.GetReference() != f.GetReference()
                    and g.IsFlipped() == f.IsFlipped()]
            near = [(g, c) for g, c in near if c and dist(fc, ((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)) < mm(15)]
            if not near:
                continue
            g, cg = rng.choice(near)
            gc = ((cg[0] + cg[2]) / 2, (cg[1] + cg[3]) / 2)
            dx, dy = gc[0] - fc[0], gc[1] - fc[1]
            depth = mm(0.4)  # дворы перекрыты на 0,4 мм: площадки ещё не касаются
            if abs(dx) >= abs(dy):
                half = (cf[2] - cf[0]) / 2 + (cg[2] - cg[0]) / 2
                tx, ty = gc[0] - math.copysign(half - depth, dx or 1), fc[1]
            else:
                half = (cf[3] - cf[1]) / 2 + (cg[3] - cg[1]) / 2
                tx, ty = fc[0], gc[1] - math.copysign(half - depth, dy or 1)
            mx, my = tx - fc[0], ty - fc[1]
            if math.hypot(mx, my) < mm(1.0):
                continue
            # всё нужное — ДО изменений платы (после Remove() обёртки SWIG могут «обезвоживаться»)
            ref, other = f.GetReference(), g.GetReference()
            old = pt(f.GetPosition())
            new = (int(old[0] + mx), int(old[1] + my))
            pads = [pt(x.GetPosition()) for x in f.Pads()]
            doomed = [t for t in board.GetTracks()
                      if any(dist(pt(t.GetStart()), q) < mm(0.6) or dist(pt(t.GetEnd()), q) < mm(0.6) for q in pads)]
            kicad.move(f, new)
            if _overlapping(board, f) != {other}:
                # не вышло (двор непрямоугольный) или деталь легла на несколько соседей сразу —
                # такое задание путает; возвращаем деталь и берём следующую
                kicad.move(f, old)
                continue
            for t in doomed:  # дорожки к старым выводам остались бы висеть: снимаем
                board.Remove(t)
            return {"refs": [ref], "other": other, "pos": _xy(new), "pos_orig": _xy(old)}
        return None

    def verify(self, board, check, rec):
        f = board.FindFootprintByReference(rec["refs"][0])
        if f is None:
            return False, f"Детали {rec['refs'][0]} нет на плате."
        hit = sorted(_overlapping(board, f))
        if hit:
            return False, f"Двор {rec['refs'][0]} перекрывает двор {', '.join(hit)}."
        if _drc_more(check, "errors", ("courtyards_overlap",)) + _drc_more(check, "warnings", ("courtyards_overlap",)):
            return False, "DRC всё ещё сообщает о перекрытии дворов."
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, f"{rec['refs'][0]} стоит свободно, но её выводы не разведены."
        return True, f"{rec['refs'][0]} стоит свободно, всё разведено."


@register
class PadNoZone(Defect):
    id = "pad_no_zone"
    title = "вывод отключён от полигона"
    lesson = 7
    why = ("У площадки выключено соединение с зоной: полигон обходит её зазором, и вывод остаётся "
           "без земли, хотя на экране он окружён медью.")
    hints = ("Неразведённое соединение в цепи полигона, хотя полигон на месте и залит (B).",
             "Площадка {pad} детали {refs} (цепь {net}) около {pos} мм не соединена с зоной.",
             "Выделите площадку {pad} детали {refs}, E → Свойства контактной площадки → «Соединение с зоной»: "
             "верните то же значение, что у соседних выводов (From parent footprint), и залейте зоны (B).")

    def inject(self, board, rng, ctx):
        znets = [(z.GetNetname(), z.GetLayer()) for z in board.Zones() if not z.GetIsRuleArea() and z.GetNetname()]
        ends = [pt(t.GetStart()) for t in board.GetTracks()] + [pt(t.GetEnd()) for t in board.GetTracks()]
        cands = []
        for f in board.GetFootprints():
            for p in f.Pads():
                if not p.GetNetname() or p.GetLocalZoneConnection() != kicad.ZONE_INHERITED:
                    continue
                if not any(n == p.GetNetname() and p.IsOnLayer(ly) for n, ly in znets):
                    continue
                c, r = pt(p.GetPosition()), max(p.GetSize().x, p.GetSize().y) / 2 + mm(0.3)
                if any(dist(c, e) < r for e in ends):
                    continue  # к площадке подходит дорожка: отключение от зоны её не оторвёт
                cands.append(p)
        if not cands:
            return None
        p = rng.choice(cands)
        rec = {"net": p.GetNetname(), "pad": p.GetNumber(), "refs": [p.GetParentFootprint().GetReference()],
               "pos": _xy(pt(p.GetPosition()))}
        p.SetLocalZoneConnection(kicad.ZONE_NONE)
        return rec

    def verify(self, board, check, rec):
        if check["unconnected"] > check["ref"]["unconnected"]:
            return False, (f"Неразведённых соединений больше, чем в эталоне: {check['unconnected']}. "
                           f"Площадка {rec['pad']} детали {rec['refs'][0]} не соединена с полигоном.")
        return True, f"Площадка {rec['pad']} детали {rec['refs'][0]} соединена с полигоном."


def _layer(board, layer):
    """Имя слоя, как на панели слоёв этой платы, и стандартное имя KiCad, если они разные:
    в демо-платах медь часто переименована (top_cu, Top_layer)."""
    name, std = board.GetLayerName(layer), board.GetStandardLayerName(layer)
    return name if name == std else f"{name} ({std})"


@register
class RefOnCopper(Defect):
    id = "ref_on_copper"
    title = "обозначение на слое меди"
    lesson = 8
    engineering = True
    why = ("Надпись на слое меди станет медью: завод вытравит её как дорожку, она может замкнуть соседние "
           "проводники, а на шелкографии обозначения детали не будет. DRC видит это, только если надпись "
           "задела чужую медь.")
    hints = ("Включите только медные слои (F.Cu, B.Cu) и поищите на них текст.",
             "Обозначение {refs} лежит на слое {layer} вместо шелкографии.",
             "Выделите надпись {refs}, E → слой {silk} (шелкография).")

    def inject(self, board, rng, ctx):
        fps = [f for f in board.GetFootprints() if f.Reference().IsVisible()
               and f.Reference().GetLayer() == (kicad.B_SilkS if f.IsFlipped() else kicad.F_SilkS)]
        if not fps:
            return None
        f = rng.choice(fps)
        silk, cu = (kicad.B_SilkS, kicad.B_Cu) if f.IsFlipped() else (kicad.F_SilkS, kicad.F_Cu)
        rec = {"refs": [f.GetReference()], "layer": _layer(board, cu), "silk": _layer(board, silk),
               "pos": _xy(pt(f.Reference().GetPosition()))}
        f.Reference().SetLayer(cu)
        return rec

    def verify(self, board, check, rec):
        f = board.FindFootprintByReference(rec["refs"][0])
        if f is None:
            return False, f"Детали {rec['refs'][0]} нет на плате."
        lay = f.Reference().GetLayer()
        if lay in (kicad.F_Cu, kicad.B_Cu):
            return False, f"Обозначение {rec['refs'][0]} всё ещё на слое {_layer(board, lay)}."
        if _drc_more(check, "errors", ("clearance", "shorting_items")):
            return False, "Надпись убрана с меди, но остались нарушения зазора."
        return True, f"Обозначение {rec['refs'][0]} на слое {_layer(board, lay)}."


def _free_segment(board, s, e, *own_pads, layer=kicad.F_Cu, gap_mm=0.6):
    """Не задевает ли отрезок чужую медь (грубо: площадки и дорожки на том же слое)."""
    gap = mm(gap_mm)
    own = {id(p) for p in own_pads}
    net = own_pads[0].GetNetname() if own_pads else None
    for f in board.GetFootprints():
        for p in f.Pads():
            if id(p) in own or not p.IsOnLayer(layer):
                continue
            r = max(p.GetSize().x, p.GetSize().y) / 2
            if p.GetNetname() != net and seg_point_dist(pt(p.GetPosition()), s, e) < r + gap:
                return False
    for t in board.GetTracks():
        if t.GetLayer() != layer and t.GetClass() != "PCB_VIA":
            continue
        if t.GetNetname() == net:
            continue
        a, b = pt(t.GetStart()), pt(t.GetEnd())
        w = width(t) / 2 + gap
        if (seg_point_dist(a, s, e) < w or seg_point_dist(b, s, e) < w or
                seg_point_dist(s, a, b) < w or seg_point_dist(e, a, b) < w or _cross(s, e, a, b)):
            return False
    x0, y0, x1, y1 = (board.GetBoardEdgesBoundingBox().GetLeft(), board.GetBoardEdgesBoundingBox().GetTop(),
                      board.GetBoardEdgesBoundingBox().GetRight(), board.GetBoardEdgesBoundingBox().GetBottom())
    m = mm(1.0)
    return all(x0 + m < q[0] < x1 - m and y0 + m < q[1] < y1 - m for q in (s, e))


def _cross(p1, p2, p3, p4):
    def o(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return (o(p1, p2, p3) * o(p1, p2, p4) < 0) and (o(p3, p4, p1) * o(p3, p4, p2) < 0)
