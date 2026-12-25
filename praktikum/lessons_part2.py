"""Автопроверка уроков 9–14 и проектов 2–4 (часть 2 курса). Без pcbnew.

Проекты узнаются по имени:
  blinky555      — уроки 9 (В) и 10 (А): своя мигалка;
  blinky555-smd  — урок 11 (мигалка на SMD);
  pic_programmer — копия демо: уроки 9 (Б), 10 (Б), 13 (А);
  usb3v3         — проект 2 (USB-C → 3,3 В);
  stm32min       — урок 12, урок 13 (Б), проект 3 (STM32G431KB);
  buck5v         — урок 14, проект 4 (понижающий 12 → 5 В).

Цепи берутся из схемы по выводам микросхем (а не по именам меток): имя цепи ученик
выбирает сам, а вывод 2 LMR33620 — всегда VIN.
"""
import csv
import re

from .lessons import (C, Need, b_decoupling, c_drc_errors, c_erc, c_footprints, c_parity, c_track_min,
                      c_unrouted, c_zone_one_piece, class_of, dist, need_pcb, need_sch, netclasses, pad_gap,
                      parse_value, pic_new_cap, point_pad_dist, same_value, seg_dist, _inside, _pic_ref, _short)

# --- общие помощники ---------------------------------------------------------------------


def _part(c):
    return c["lib"].split(":")[-1]


def _refs(net, test):
    """Обозначения деталей, у которых имя символа проходит test(имя)."""
    return sorted(r for r, c in net.comps.items() if test(_part(c)))


def _is_c(p):
    return p in ("C", "C_Small", "C_Polarized", "C_Polarized_Small", "C_Polarized_US", "C_US")


def _is_r(p):
    return p in ("R", "R_Small", "R_US", "R_Small_US")


def _nets(net, ref):
    return set(net.between(ref).values())


def _between(net, test, a, b, value=None):
    """Детали (по test имени символа), соединяющие цепи a и b; value — номинал."""
    return [r for r in _refs(net, test) if _nets(net, r) == {a, b} and
            (value is None or same_value(net.comps[r]["value"], value))]


def _one(net, test, what):
    refs = _refs(net, test)
    if not refs:
        raise Need(f"в схеме нет {what}")
    return refs[0]


def _gnd(name):
    return bool(name) and "GND" in name.upper()


def _dru(prj):
    f = prj.folder / f"{prj.name}.kicad_dru"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def _rule_violations(prj, rule):
    d = prj.drc()
    return [i for i in d["errors"] + d["warnings"] if f"'{rule}'" in i["description"]]


def c_rule_text(rule, *needles):
    """В .kicad_dru есть правило rule (и в файле есть все строки needles)."""
    def f(prj):
        text = _dru(prj)
        if not text:
            return False, f"нет файла {prj.name}.kicad_dru: Файл → Параметры платы → Особые правила (File → Board Setup → Custom Rules), затем OK"
        if f'"{rule}"' not in text:
            return False, f"в {prj.name}.kicad_dru нет правила \"{rule}\""
        miss = [n for n in needles if n not in text]
        if miss:
            return False, f"правило есть, но в файле нет: {', '.join(miss)}"
        return True, f"правило \"{rule}\" записано"
    return f


def c_silk(pattern, label):
    def f(prj):
        need_pcb(prj)
        texts = [t["text"] for t in prj.board().texts if "Silk" in t["layer"]]
        texts += [str(x[2]) for fp in prj.board().fps for x in fp["node"][1:]
                  if isinstance(x, list) and x and x[0] in ("fp_text", "property") and len(x) > 2]
        hit = next((t for t in texts if re.search(pattern, t, re.I)), None)
        return (True, f"на шелкографии: «{hit}»") if hit else (False, f"на шелкографии нет надписи {label}")
    return f


def c_testpoints(nets_fn, label):
    """Контрольные точки (символы TestPoint*) на цепях nets_fn(prj) → {подпись: цепь}."""
    def f(prj):
        need_sch(prj)
        net = prj.net()
        want = nets_fn(prj)
        tps = _refs(net, lambda p: p.startswith("TestPoint"))
        have = {n for r in tps for n in _nets(net, r)}
        miss = [k for k, n in want.items() if n not in have]
        if miss:
            return False, f"нет контрольной точки на: {', '.join(miss)} (Connector:TestPoint в схеме)"
        return True, f"контрольные точки: {label}"
    return f


def c_power_class(nets_fn, width):
    """Цепи nets_fn(prj) в классе, у которого ширина не меньше width."""
    def f(prj):
        need_sch(prj)
        pro = prj.pro()
        cls = netclasses(pro)
        bad = []
        for n in nets_fn(prj):
            c = class_of(pro, n)
            w = float((cls.get(c) or {}).get("track_width") or 0)
            if w < width - 1e-6:
                bad.append(f"{n} — класс {c} ({w:g} мм)")
        if bad:
            return False, f"ширина класса меньше {width:g} мм: " + "; ".join(bad)
        return True, f"силовые цепи в классе с шириной от {width:g} мм"
    return f


def c_smaller(area_max, label):
    def f(prj):
        need_pcb(prj)
        o = prj.board().outline()
        if not o:
            return False, "нет контура на слое Edge.Cuts"
        w, h = o[2] - o[0], o[3] - o[1]
        return (w * h < area_max), f"плата {w:g} × {h:g} мм" + ("" if w * h < area_max else f", а должна быть меньше {label}")
    return f


def runs(board, layer):
    """Непрерывные куски дорожек на слое: [(цепь, длина)]. Куски стыкуются по концам."""
    segs = [t for t in board.tracks if t["layer"] == layer]
    parent = list(range(len(segs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ends = {}
    for i, t in enumerate(segs):
        for p in (t["a"], t["b"]):
            k = (round(p[0], 3), round(p[1], 3))
            if k in ends:
                parent[find(i)] = find(ends[k])
            else:
                ends[k] = i
    out = {}
    for i, t in enumerate(segs):
        r = find(i)
        net, length = out.get(r, (t["net"], 0.0))
        out[r] = (net, length + t["len"])
    return list(out.values())


def c_runs_short(limit, layer="B.Cu"):
    def f(prj):
        need_pcb(prj)
        rs = runs(prj.board(), layer)
        if not rs:
            return True, f"на {layer} дорожек нет"
        long = sorted((r for r in rs if r[1] >= limit), key=lambda r: -r[1])
        if long:
            return False, f"на {layer} кусков дорожек от {limit:g} мм: " + \
                ", ".join(f"{n or 'без цепи'} {length:.1f} мм" for n, length in long[:4])
        return True, f"все дорожки на {layer} короче {limit:g} мм (самая длинная {max(r[1] for r in rs):.1f})"
    return f


def _net_len(board, name):
    return sum(t["len"] for t in board.tracks if t["net"] == name)


def _vias_near(board, net_ok, center, radius):
    return [v for v in board.vias if net_ok(v["net"]) and dist(v["pos"], center) <= radius]


# --- урок 9 -------------------------------------------------------------------------------

def pic_fewer_pieces(prj):
    need_pcb(prj)
    ref = sum(z["fills"].get("B.Cu", 0) for z in _pic_ref().zones if z["net"] == "GND")
    zs = [z for z in prj.drc()["filled"].zones if z["net"] == "GND" and "B.Cu" in z["layers"] and not z["keepout"]]
    got = sum(z["fills"].get("B.Cu", 0) for z in zs)
    if not zs:
        return False, "полигона GND на B.Cu нет"
    return (got < ref), f"кусков земли на B.Cu: {got} (у автора демо {ref})" + \
        ("" if got < ref else " — перенесите наверх дорожки, которые её режут")


# --- урок 10: развязка pic_programmer -----------------------------------------------------

def _pic_cap(prj):
    """Новый конденсатор у вывода 14 U2: (посадочное место, площадка питания, вывод 14)."""
    need_pcb(prj)
    ref = {f["ref"] for f in _pic_ref().fps}
    b = prj.board()
    u2 = b.pad("U2", "14")
    if not u2:
        raise Need("на плате нет вывода 14 U2")
    best = None
    for f in b.fps:
        if f["ref"] in ref or not f["ref"].startswith("C"):
            continue
        nets = {p["net"] for p in f["pads"]}
        if u2["net"] in nets and any(_gnd(n) for n in nets):
            p = min((p for p in f["pads"] if p["net"] == u2["net"]), key=lambda p: dist(p["pos"], u2["pos"]))
            if best is None or dist(p["pos"], u2["pos"]) < dist(best[1]["pos"], u2["pos"]):
                best = (f, p)
    if not best:
        raise Need(f"нового конденсатора между питанием U2 ({u2['net']}) и GND на плате нет")
    return best[0], best[1], u2


def pic_cap_side_via(prj):
    f, _, _ = _pic_cap(prj)
    b = prj.board()
    u2 = b.fp("U2")
    bad = []
    if f["layer"][0] != u2["layer"][0]:
        bad.append(f"{f['ref']} на другой стороне, чем U2")
    gp = next((p for p in f["pads"] if _gnd(p["net"])), None)
    if gp and gp["drill"] == 0:
        vs = [v for v in b.vias if _gnd(v["net"])]
        d = min((point_pad_dist(v["pos"], gp) for v in vs), default=None)
        if d is None or d > 1.5:
            bad.append(f"нет перехода на землю у площадки GND {f['ref']}" +
                       ("" if d is None else f" (ближайший в {d:.1f} мм, нужно ≤ 1.5)"))
    if bad:
        return False, "; ".join(bad)
    how = "площадка выводная — она сама переход" if gp and gp["drill"] else "переход у площадки"
    return True, f"{f['ref']} на стороне U2, земля: {how}"


# --- урок 11: мигалка на SMD ---------------------------------------------------------------

SMD_TABLE = {"NE555P": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "NE555D": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
             "R": "Resistor_SMD:R_0805_2012Metric", "C": "Capacitor_SMD:C_0805_2012Metric",
             "C_Polarized": "Capacitor_SMD:C_0805_2012Metric", "LED": "LED_SMD:LED_0805_2012Metric"}
SMD_ALT = {"NE555P": "Package_SO:SOIC-8_3.9x4.9mm*", "NE555D": "Package_SO:SOIC-8_3.9x4.9mm*",
           "R": "Resistor_SMD:R_0805*", "C": "Capacitor_SMD:C_0805*", "C_Polarized": "Capacitor_*SMD:*",
           "LED": "LED_SMD:LED_0805*"}


def _files(prj, patterns, depth=2):
    out = []
    for pat in patterns:
        for k in range(depth + 1):
            out += prj.folder.glob("/".join(["*"] * k + [pat]))
    return sorted({f for f in out if f.is_file()}, key=lambda f: -f.stat().st_mtime)


def expand_refs(text):
    """Обозначения из текста перечня; диапазоны KiCad «C1-C3» разворачиваются в C1, C2, C3."""
    out = []
    for m in re.finditer(r"\b([A-Za-z]+)(\d+)(?:-(?:\1)?(\d+))?\b", text):
        a, b = int(m.group(2)), int(m.group(3) or m.group(2))
        out += [f"{m.group(1)}{i}" for i in range(a, b + 1)] if 0 <= b - a < 1000 else [m.group(1) + m.group(2)]
    return out


def _words(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    return set(expand_refs(text))


def c_pos_file(prj):
    need_pcb(prj)
    smd = sorted(f["ref"] for f in prj.board().fps if f["pads"] and all(p["type"] == "smd" for p in f["pads"]))
    files = [f for f in _files(prj, ["*.pos", "*pos*.csv", "*cpl*.csv", "*CPL*.csv"])]
    if not files:
        return False, "файла координат нет (Файл → Файлы для производства → Расположение компонентов; File → Fabrication Outputs → Component Placement, CSV)"
    words = _words(files[0])
    miss = [r for r in smd if r not in words]
    if miss:
        return False, f"в {files[0].name} нет SMD-деталей: {', '.join(miss)}"
    return True, f"{files[0].name}: все {len(smd)} SMD-деталей"


def c_bom_file(prj):
    need_sch(prj)
    refs = sorted(r for r in prj.net().comps if not r.startswith(("#", "H")))
    files = [f for f in _files(prj, ["*bom*.csv", "*BOM*.csv", "*.csv"])
             if not re.search(r"pos|cpl", f.name, re.I)]
    for f in files:
        try:
            head = next(csv.reader(f.open(encoding="utf-8", errors="replace")), [])
        except (OSError, csv.Error):
            continue
        if any(re.search(r"\bref|designator", h, re.I) for h in head):  # Refs, Reference, Designator
            words = _words(f)
            miss = [r for r in refs if r not in words]
            if miss:
                return False, f"в {f.name} нет: {', '.join(miss)}"
            return True, f"{f.name}: все {len(refs)} деталей"
    return False, "перечня (BOM: CSV со столбцом Refs, Reference или Designator) нет: схема → Инструменты → Сформировать перечень элементов (BOM) (Tools → Generate Bill of Materials)"


# --- урок 12 и проект 3: STM32G431KB --------------------------------------------------------

def _mcu(prj):
    need_sch(prj)
    net = prj.net()
    u = _one(net, lambda p: p.startswith("STM32G431K"), "MCU_ST_STM32G4:STM32G431KBTx")
    pin = {p: net.net_of(u, p) for p in ("1", "2", "3", "4", "14", "15", "16", "17", "21", "22", "23", "24",
                                         "31", "32")}
    return net, u, pin


def s_supply(prj):
    net, u, n = _mcu(prj)
    bad = []
    g = n["16"]
    if not _gnd(g):
        bad.append("вывод 16 (VSS) не на GND")
    for p in ("14", "32"):
        if n[p] != g:
            bad.append(f"вывод {p} ({'VSSA' if p == '14' else 'VSS'}) не на земле")
    if not n["1"] or n["1"] != n["17"] or _gnd(n["1"]):
        bad.append("VDD (выводы 1 и 17) не на одной цепи питания")
    if not n["15"] or _gnd(n["15"]):
        bad.append("VDDA (вывод 15) не подключён — без него МК не работает")
    return (False, "; ".join(bad)) if bad else (True, f"VDD {n['1']}, VDDA {n['15']}, VSS {g}")


def s_decap_sch(prj):
    net, u, n = _mcu(prj)
    v, a, g = n["1"], n["15"], n["16"]
    c100 = _between(net, _is_c, v, g, 100e-9)
    bad = []
    if a == v:
        if len(c100) < 3:
            bad.append(f"100 нФ на VDD/VDDA: {len(c100)} из 3 (по одному на выводы 1, 17, 15)")
    else:
        if len(c100) < 2:
            bad.append(f"100 нФ на VDD: {len(c100)} из 2 (выводы 1 и 17)")
        if not _between(net, _is_c, a, g, 100e-9):
            bad.append("нет 100 нФ на VDDA")
    if not _between(net, _is_c, v, g, 10e-6):
        bad.append("нет 10 мкФ на VDD")
    if not _between(net, _is_c, a, g, 1e-6):
        bad.append("нет 1 мкФ на VDDA")
    return (False, "; ".join(bad)) if bad else (True, "развязка VDD и VDDA по уроку 12")


def s_nrst_boot(prj):
    net, u, n = _mcu(prj)
    g = n["16"]
    bad = []
    if not n["4"] or not _between(net, _is_c, n["4"], g, 100e-9):
        bad.append("нет 100 нФ с NRST (вывод 4) на землю")
    if not n["31"] or not _between(net, _is_r, n["31"], g, 10e3):
        bad.append("нет 10 кОм с BOOT0 (вывод 31) на землю")
    return (False, "; ".join(bad)) if bad else (True, "NRST — 100 нФ, BOOT0 — 10 кОм на землю")


def s_swd(prj):
    net, u, n = _mcu(prj)
    want = {"3V3": n["1"], "SWDIO (23)": n["23"], "SWCLK (24)": n["24"], "NRST (4)": n["4"], "GND": n["16"]}
    best, best_miss = None, list(want)
    for r in _refs(net, lambda p: p.startswith("Conn")):
        have = _nets(net, r)
        miss = [k for k, x in want.items() if not x or x not in have]
        if len(miss) < len(best_miss):
            best, best_miss = r, miss
    if best_miss:
        return False, ("нет разъёма отладки" if best is None else f"на разъёме {best} нет: {', '.join(best_miss)}")
    return True, f"разъём {best}: 3V3, SWDIO, SWCLK, NRST, GND"


def s_led(prj):
    net, u, n = _mcu(prj)
    mcu_nets = {x for x in net.between(u).values() if x and not _gnd(x)} - {n["1"], n["15"]}
    for d in _refs(net, lambda p: p.startswith("LED")):
        dn = _nets(net, d)
        if dn & mcu_nets:
            return True, f"{d} на выводе МК"
        for r in _refs(net, _is_r):
            rn = _nets(net, r)
            shared = {x for x in rn & dn if not _gnd(x)}  # общая с LED цепь — не земля (её делят все)
            if shared and (rn - shared) & mcu_nets:
                return True, f"{d} через {r} на выводе МК"
    return False, "нет светодиода на свободном выводе МК"


def _decap_pairs(prj):
    """Для выводов 1, 17, 15 — свой 100 нФ: [(вывод, конденсатор, зазор мм)]."""
    need_pcb(prj)
    net, u, n = _mcu(prj)
    b = prj.board()
    caps = _between(net, _is_c, n["1"], n["16"], 100e-9)
    if n["15"] != n["1"]:
        caps += _between(net, _is_c, n["15"], n["16"], 100e-9)
    options = []
    for pin in ("1", "17", "15"):
        pp = b.pad(u, pin)
        if pp is None:
            raise Need(f"{u} ещё нет на плате")
        for c in caps:
            fp = b.fp(c)
            if fp is None:
                continue
            same = [p for p in fp["pads"] if p["net"] == pp["net"]]
            if same:
                options.append((min(pad_gap(p, pp) for p in same), pin, c))
    used_pin, used_cap, out = set(), set(), []
    for d, pin, c in sorted(options):
        if pin not in used_pin and c not in used_cap:
            used_pin.add(pin)
            used_cap.add(c)
            out.append((pin, c, d))
    return out, [p for p in ("1", "17", "15") if p not in used_pin]


def s_decap_place(limit):
    def f(prj):
        pairs, lone = _decap_pairs(prj)
        bad = [f"{c} у вывода {p}: {d:.1f} мм" for p, c, d in pairs if d > limit]
        if lone:
            bad.append("без своего 100 нФ на плате: выводы " + ", ".join(lone))
        msg = ", ".join(f"вывод {p} — {c} {d:.1f} мм" for p, c, d in sorted(pairs, key=lambda x: int(x[0])))
        return (False, "; ".join(bad) + f" (нужно ≤ {limit:g})") if bad else (True, msg)
    return f


def _xtal(prj):
    net, u, n = _mcu(prj)
    y = _refs(net, lambda p: p.startswith("Crystal"))
    return net, u, n, (y[0] if y else None)


def s_xtal_tracks(prj):
    need_pcb(prj)
    net, u, n, y = _xtal(prj)
    if not y:
        return None, "кварца в схеме нет (он по желанию)"
    b = prj.board()
    lens = {p: _net_len(b, n[p]) for p in ("2", "3") if n[p]}
    if not lens or not any(lens.values()):
        return None, "дорожек кварца ещё нет"
    long = [f"вывод {p}: {x:.1f} мм" for p, x in lens.items() if x >= 10]
    msg = ", ".join(f"вывод {p} — {x:.1f} мм" for p, x in lens.items())
    return (False, "длинные дорожки кварца: " + ", ".join(long)) if long else (True, msg)


def s_xtal_area(prj):
    need_pcb(prj)
    b = prj.board()
    zs = [z for z in b.zones if z["name"] == "XTAL_KEEPOUT"]
    if not zs:
        return False, "нет области правил с именем XTAL_KEEPOUT (Ctrl+Shift+K, вкладка с именем)"
    net, u, n, y = _xtal(prj)
    if y:
        fp = b.fp(y)
        if fp and not any(z["pts"] and _inside(fp["pos"], z["pts"]) for z in zs):
            return False, f"область XTAL_KEEPOUT есть, но кварц {y} не внутри неё"
    return True, "область XTAL_KEEPOUT" + (f" вокруг {y}" if y else "")


def c_rule_quiet(rule):
    def f(prj):
        need_pcb(prj)
        if f'"{rule}"' not in _dru(prj):
            return None, f"правила {rule} ещё нет"
        bad = _rule_violations(prj, rule)
        return (False, f"правило {rule}: нарушений {len(bad)}. {_short(bad, 2)}") if bad else \
            (True, f"правило {rule} молчит")
    return f


def s_usb_pair(prj):
    need_pcb(prj)
    net, u, n = _mcu(prj)
    dm, dp = n["21"], n["22"]
    if not dm or not dp:
        return False, "выводы 21 (PA11, D−) и 22 (PA12, D+) не подключены"
    b = prj.board()
    lm, lp = _net_len(b, dm), _net_len(b, dp)
    if not lm or not lp:
        return None, "USB-пара ещё не разведена"
    vias = [v for v in b.vias if v["net"] in (dm, dp)]
    bad = []
    if vias:
        bad.append(f"переходов на паре: {len(vias)}")
    if abs(lm - lp) > 1.0:
        bad.append(f"разница длин {abs(lm - lp):.2f} мм")
    msg = f"{dp} {lp:.1f} мм, {dm} {lm:.1f} мм"
    return (False, msg + "; " + "; ".join(bad) + " (нужно: 0 переходов, разница ≤ 1 мм)") if bad else \
        (True, msg + ", без переходов")


def _p3_tp(prj):
    net, u, n = _mcu(prj)
    return {"3V3": n["1"], "GND": n["16"], "NRST": n["4"]}


# --- проект 2: USB-C → 3,3 В ---------------------------------------------------------------

P2_TABLE = {"USB_C_Receptacle_USB2.0_16P": "Connector_USB:USB_C_Receptacle_GCT_USB4085",
            "AP2112K-3.3": "Package_TO_SOT_SMD:SOT-23-5", "C": "Capacitor_SMD:C_0805_2012Metric",
            "R": "Resistor_SMD:R_0805_2012Metric", "LED": "LED_SMD:LED_0805_2012Metric",
            "Conn_01x02": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"}
P2_ALT = {"USB_C_Receptacle_USB2.0_16P": "Connector_USB:USB_C_Receptacle_*", "C": "Capacitor_SMD:C_0805*",
          "R": "Resistor_SMD:R_0805*", "LED": "LED_SMD:LED_0805*", "Conn_01x02": "Connector_*"}


def _p2(prj):
    need_sch(prj)
    net = prj.net()
    u = _one(net, lambda p: p.startswith("AP2112K"), "Regulator_Linear:AP2112K-3.3")
    j = _one(net, lambda p: p.startswith("USB_C_Receptacle"), "Connector:USB_C_Receptacle_USB2.0_16P")
    n = {k: net.net_of(u, p) for k, p in (("vin", "1"), ("gnd", "2"), ("en", "3"), ("vout", "5"))}
    n.update({k: net.net_of(j, p) for k, p in (("vbus", "A4"), ("cc1", "A5"), ("cc2", "B5"), ("jgnd", "A1"))})
    return net, u, j, n


def p2_topology(prj):
    net, u, j, n = _p2(prj)
    bad = []
    if not n["vin"] or n["vin"] != n["vbus"]:
        bad.append("VIN (вывод 1) не на VBUS разъёма")
    if n["en"] != n["vin"]:
        bad.append("EN (вывод 3) не на VIN — стабилизатор будет выключен")
    if not _gnd(n["gnd"]) or n["jgnd"] != n["gnd"]:
        bad.append("земля разъёма и U1 не одна цепь GND")
    r1 = _between(net, _is_r, n["cc1"], n["gnd"], 5.1e3) if n["cc1"] else []
    r2 = _between(net, _is_r, n["cc2"], n["gnd"], 5.1e3) if n["cc2"] else []
    if n["cc1"] and n["cc1"] == n["cc2"]:
        bad.append("CC1 и CC2 соединены вместе — нужен свой 5.1 кОм на каждый")
    elif not r1 or not r2:
        bad.append("нет 5.1 кОм с " + " и ".join(k for k, r in (("CC1", r1), ("CC2", r2)) if not r) + " на GND")
    if not _between(net, _is_c, n["vin"], n["gnd"], 10e-6):
        bad.append("нет 10 мкФ на входе (VIN–GND)")
    if not _between(net, _is_c, n["vout"], n["gnd"], 10e-6):
        bad.append("нет 10 мкФ на выходе (VOUT–GND)")
    if not _refs(net, lambda p: p.startswith("LED")):
        bad.append("нет светодиода")
    return (False, "; ".join(bad)) if bad else (True, "схема как в проекте 2")


def p2_caps_near(limit):
    def f(prj):
        need_pcb(prj)
        net, u, j, n = _p2(prj)
        b = prj.board()
        out, bad = [], []
        for side, pin in (("vin", "1"), ("vout", "5")):
            pp = b.pad(u, pin)
            if pp is None:
                raise Need(f"{u} ещё нет на плате")
            best = None
            for c in _between(net, _is_c, n[side], n["gnd"], 10e-6):
                fp = b.fp(c)
                for p in (fp or {"pads": []})["pads"]:
                    if p["net"] == pp["net"] and (best is None or pad_gap(p, pp) < best[1]):
                        best = (c, pad_gap(p, pp))
            if best is None:
                bad.append(f"конденсатора у вывода {pin} на плате нет")
                continue
            out.append(f"{best[0]} — {best[1]:.1f} мм до вывода {pin}")
            if best[1] > limit:
                bad.append(f"{best[0]} в {best[1]:.1f} мм от вывода {pin}")
        return (False, "; ".join(bad) + f" (нужно ≤ {limit:g} мм от края до края)") if bad else (True, ", ".join(out))
    return f


def c_gnd_vias_near(ref_fn, n_min, radius):
    def f(prj):
        need_pcb(prj)
        ref = ref_fn(prj)
        fp = prj.board().fp(ref)
        if fp is None:
            raise Need(f"{ref} ещё нет на плате")
        vs = _vias_near(prj.board(), _gnd, fp["pos"], radius)
        return (len(vs) >= n_min), f"переходов GND в {radius:g} мм от {ref}: {len(vs)}" + \
            ("" if len(vs) >= n_min else f" (нужно от {n_min})")
    return f


# --- урок 14 и проект 4: понижающий на LMR33620 ----------------------------------------------

def _p4(prj):
    need_sch(prj)
    net = prj.net()
    u = _one(net, lambda p: p.startswith("LMR33620"), "Regulator_Switching:LMR33620ADDA")
    n = {k: net.net_of(u, p) for k, p in (("gnd", "1"), ("vin", "2"), ("en", "3"), ("fb", "5"),
                                          ("vcc", "6"), ("boot", "7"), ("sw", "8"))}
    ls = [r for r in _refs(net, lambda p: p.startswith("L")) if n["sw"] in _nets(net, r) and len(_nets(net, r)) == 2]
    n["vout"] = (_nets(net, ls[0]) - {n["sw"]}).pop() if ls else None
    n["L"] = ls[0] if ls else None
    return net, u, n


def p4_topology(prj):
    net, u, n = _p4(prj)
    bad = []
    if not n["L"]:
        bad.append("нет катушки между SW (вывод 8) и выходом")
    if not _gnd(n["gnd"]):
        bad.append("вывод 1 не на GND")
    rt = _refs(net, _is_r)
    top = [r for r in rt if n["vout"] and _nets(net, r) == {n["vout"], n["fb"]}]
    bot = [r for r in rt if _nets(net, r) == {n["fb"], n["gnd"]}]
    if not top or not bot:
        bad.append("нет делителя VOUT → FB → GND")
    else:
        t, b_ = parse_value(net.comps[top[0]]["value"]), parse_value(net.comps[bot[0]]["value"])
        if t and b_:
            v = 1.0 * (1 + t / b_)
            if not 4.9 <= v <= 5.1:
                bad.append(f"делитель {top[0]}/{bot[0]} даёт {v:.2f} В, а нужно 5 В")
        else:
            bad.append("у резисторов делителя нет номиналов")
    cin = _between(net, _is_c, n["vin"], n["gnd"])
    if len(cin) < 2:
        bad.append(f"входных конденсаторов {len(cin)} из 2 (10 мкФ + 220 нФ)")
    cout = sum(parse_value(net.comps[c]["value"]) or 0 for c in _between(net, _is_c, n["vout"], n["gnd"])) \
        if n["vout"] else 0
    if cout < 88e-6 * 0.99:
        bad.append(f"выходная ёмкость {cout * 1e6:.0f} мкФ, нужно 4 × 22 мкФ")
    if not _between(net, _is_c, n["boot"], n["sw"], 100e-9):
        bad.append("нет 100 нФ BOOT–SW")
    if not _between(net, _is_c, n["vcc"], n["gnd"], 1e-6):
        bad.append("нет 1 мкФ на VCC (вывод 6)")
    if n["en"] != n["vin"]:
        bad.append("EN (вывод 3) не на VIN")
    return (False, "; ".join(bad)) if bad else (True, "схема по таблице из технического описания, выход ≈ 5 В")


def p4_cin_near(limit):
    def f(prj):
        need_pcb(prj)
        net, u, n = _p4(prj)
        b = prj.board()
        pv, pg = b.pad(u, "2"), b.pad(u, "1")
        if not pv or not pg:
            raise Need(f"{u} ещё нет на плате")
        best = None
        for c in _between(net, _is_c, n["vin"], n["gnd"]):
            fp = b.fp(c)
            if not fp:
                continue
            gv = min((pad_gap(p, pv) for p in fp["pads"] if p["net"] == pv["net"]), default=99)
            gg = min((pad_gap(p, pg) for p in fp["pads"] if p["net"] == pg["net"]), default=99)
            if best is None or max(gv, gg) < max(best[1], best[2]):
                best = (c, gv, gg)
        if not best:
            return None, "входных конденсаторов на плате ещё нет"
        c, gv, gg = best
        ok = gv <= limit and gg <= limit
        return ok, f"{c}: до VIN {gv:.1f} мм, до GND {gg:.1f} мм" + ("" if ok else f" (нужно ≤ {limit:g})")
    return f


def p4_fb_away(min_gap):
    def f(prj):
        need_pcb(prj)
        net, u, n = _p4(prj)
        b = prj.board()
        fb = [t for t in b.tracks if t["net"] == n["fb"]]
        if not fb:
            return None, "дорожки FB ещё нет"
        sw_tr = [t for t in b.tracks if t["net"] == n["sw"]]
        pads = [p for fp in b.fps for p in fp["pads"] if p["net"] == n["sw"] or fp["ref"] == n["L"]]
        worst = None
        for t in fb:
            steps = max(1, int(t["len"] / 0.2))
            for k in range(steps + 1):
                pt = (t["a"][0] + (t["b"][0] - t["a"][0]) * k / steps, t["a"][1] + (t["b"][1] - t["a"][1]) * k / steps)
                ds = [seg_dist(pt, s["a"], s["b"]) - s["width"] / 2 for s in sw_tr if s["layer"] == t["layer"]]
                ds += [point_pad_dist(pt, p) for p in pads]
                if ds:
                    d = min(ds) - t["width"] / 2
                    worst = d if worst is None else min(worst, d)
        if worst is None:
            return True, "меди SW рядом с FB нет"
        return (worst >= min_gap), f"FB ближе всего к SW и {n['L']}: {max(worst, 0):.2f} мм" + \
            ("" if worst >= min_gap else f" (нужно ≥ {min_gap:g})")
    return f


def p4_power_tracks(prj):
    net, u, n = _p4(prj)
    nets = {x for x in (n["vin"], n["sw"], n["vout"]) if x}
    return c_track_min(0.8, nets, "дорожки VIN, SW, VOUT")(prj)


def p4_thermal(prj):
    need_pcb(prj)
    net, u, n = _p4(prj)
    fp = prj.board().fp(u)
    if fp is None:
        raise Need(f"{u} ещё нет на плате")
    ep = max((p for p in fp["pads"] if p["num"] == "9"), key=lambda p: p["size"][0] * p["size"][1], default=None)
    th = [p for p in fp["pads"] if p["drill"] > 0 and _gnd(p["net"])]
    vs = [v for v in prj.board().vias if _gnd(v["net"]) and ep and point_pad_dist(v["pos"], ep) == 0]
    k = len(th) + len(vs)
    return (k >= 4), f"тепловых переходов под площадкой {u}: {k}" + ("" if k >= 4 else " (нужно от 4)")


def _p4_power(prj):
    net, u, n = _p4(prj)
    return [x for x in (n["vin"], n["vout"], n["gnd"]) if x]


def _p4_tp(prj):
    net, u, n = _p4(prj)
    return {"VIN": n["vin"], "VOUT": n["vout"], "SW": n["sw"], "GND": n["gnd"]}


def _vcc_pic(prj):
    need_pcb(prj)
    bad = [i for i in _rule_violations(prj, "vcc_pic_min_0.5")]
    if not bad:
        return False, "нарушений правила vcc_pic_min_0.5 нет: правило не сработало или дорожки уже расширены"
    return True, f"нарушений правила vcc_pic_min_0.5: {len(bad)} (у автора курса 6)"


def _power_rule(prj):
    text = _dru(prj)
    for m in re.finditer(r'\(rule\s+"([^"]*)"(.*?)(?=\(rule\s|\Z)', text, re.S):
        body = m.group(2)
        cl = re.search(r"clearance\s*\(min\s*([\d.]+)\s*mm", body)
        if cl and "POWER" in body and float(cl.group(1)) >= 0.5 - 1e-6:
            return True, f"правило \"{m.group(1)}\": зазор POWER {cl.group(1)} мм"
    return False, "правила зазора ≥ 0.5 мм для класса POWER в файле правил нет"


# --- описание уроков ------------------------------------------------------------------------

DRC0 = C("DRC: 0 ошибок", c_drc_errors(), "Проверка → Проверка правил проектирования (Inspect → Design Rules Checker), оба флажка.")
UNR0 = C("Неразведённых соединений: 0", c_unrouted(), "Счётчик «Не разведено» (Unrouted) внизу слева = 0.")
PAR = C("Плата совпадает со схемой", c_parity, "Сохраните схему, на плате F8 → «Обновить плату» (Update PCB).")
ERC0 = C("ERC: 0 ошибок", c_erc(False), "Схема → Проверка → Проверка электрических правил (Inspect → Electrical Rules Checker); PWR_FLAG на питании и земле.")

PART2 = [
    # мигалка: уроки 9 и 10
    {"project": "blinky555", "lesson": "9", "title": "Земля и обратный ток (своя мигалка)", "tasks": [
        {"key": "В", "title": "Своя мигалка", "required": True, "checks": [
            C("Каждая дорожка на B.Cu короче 10 мм", c_runs_short(10.0),
              "Длинные куски на B.Cu перенесите наверх; снизу — только короткие нырки под препятствием."),
            C("Земля на B.Cu одним куском", c_zone_one_piece("GND", "B.Cu"),
              "Скройте верхний слой, залейте (B): что режет землю — наверх."),
        ]}],
     "manual": ["А, Б — на копии pic_programmer: проверка в её проекте.",
                "В. Короткие нырки идут поперёк потока земли, а не вдоль."]},
    {"project": "blinky555", "lesson": "10", "title": "Развязка (своя мигалка)", "tasks": [
        {"key": "А", "title": "Развязка мигалки", "required": True, "checks": [
            C("C3 (100 нФ) не дальше 5 мм от выводов 8 и 1", b_decoupling(5.0),
              "Поставьте C3 вплотную к выводам 8 и 1 NE555; Ctrl+Shift+M."),
            C("Дорожки +9V и GND разведены", c_unrouted("+9V"), "Разведите питание через площадку C3."),
        ]}],
     "manual": ["А. Путь тока «питание → C3 → вывод 8»: дорожка питания заходит на площадку C3, а потом к выводу.",
                "В. П-фильтр: бусина в цепи питания, а не в земле; 100 нФ между бусиной и ИС."]},
    # мигалка на SMD: урок 11
    {"project": "blinky555-smd", "lesson": "11", "title": "SMD-детали и подготовка к сборке", "tasks": [
        {"key": "А", "title": "Мигалка на SMD", "required": True, "checks": [
            C("Посадочные места SMD: 0805 и SOIC-8", c_footprints(SMD_TABLE, alt=SMD_ALT),
              "«Назначить посад. места» (Assign Footprints): R и C — 0805, NE555 — SOIC-8, светодиод — LED_0805."),
            C("Плата меньше 50 × 35 мм", c_smaller(50 * 35, "50 × 35 мм (площадью)"),
              "Сдвиньте детали плотнее и уменьшите контур Edge.Cuts."),
            DRC0, PAR,
        ]},
        {"key": "В", "title": "Файлы для сборки", "required": True, "checks": [
            C("Файл координат со всеми SMD-деталями", c_pos_file,
              "Файл → Файлы для производства → Расположение компонентов (File → Fabrication Outputs → Component Placement): CSV, мм, в папку проекта."),
            C("Перечень деталей (BOM)", c_bom_file,
              "Схема → Инструменты → Сформировать перечень элементов (BOM) → Экспорт (Tools → Generate Bill of Materials → Export) (CSV) в папку проекта."),
        ]}],
     "manual": ["А. Метка первого вывода SOIC-8 и светодиода видна на шелкографии после пайки.",
                "Б. Доля пасты на площадке QFN — 50–80 % (KLC F6.3).",
                "В. В предпросмотре завода все детали на местах и с правильным поворотом."]},
    # копия pic_programmer: уроки 9, 10, 13
    {"project": "pic_programmer", "lesson": "9", "title": "Земля: исправить разрезы (копия pic_programmer)",
     "tasks": [{"key": "Б", "title": "Исправить", "required": True, "checks": [
         C("Кусков земли на B.Cu меньше, чем у автора", pic_fewer_pieces,
           "Перенесите CLOCK-RB6 на F.Cu там, где она режет землю; снизу оставьте короткие нырки; B."),
         DRC0, UNR0,
     ]}],
     "manual": ["А. Назовите дорожки, разрезающие землю, и нарисуйте путь обратного тока такта."]},
    {"project": "pic_programmer", "lesson": "10", "title": "Развязка: исправить демо (копия pic_programmer)",
     "tasks": [{"key": "Б", "title": "Исправить демо", "required": True, "checks": [
         C("Новый 100 нФ у вывода 14 U2 (≤ 5 мм), в схеме и на плате",
           pic_new_cap,
           "Сначала в схему Device:C 100 нФ между питанием U2 и GND, затем F8; у вывода 14."),
         C("На стороне U2, переход на землю у площадки", pic_cap_side_via,
           "Конденсатор — на той же стороне; переход GND — прямо у его площадки (≤ 1.5 мм)."),
         PAR,
     ]}],
     "manual": []},
    {"project": "pic_programmer", "lesson": "13", "title": "Свои правила DRC (копия pic_programmer)",
     "tasks": [
         {"key": "А", "title": "Правило ширины", "required": True, "checks": [
             C("Правило vcc_pic_min_0.5 в файле правил",
               c_rule_text("vcc_pic_min_0.5", "track_width", "/pic_sockets/VCC_PIC"),
               "Файл → Параметры платы → Особые правила (File → Board Setup → Custom Rules): текст правила из урока, «Проверить синтаксис правил» (Check Rule Syntax), OK."),
             C("DRC находит узкие куски VCC_PIC", _vcc_pic,
               "Если нарушений 0 — в правиле ошибка (kicad-cli молча пропускает правила с ошибкой): «Проверить синтаксис правил» (Check Rule Syntax)."),
         ]},
         {"key": "В", "title": "Зазор для POWER", "required": False, "checks": [
             C("Правило зазора для класса POWER", _power_rule,
               "Графический редактор правил (Graphical Rules): зазор между POWER и остальными ≥ 0.5 мм; посмотрите текст."),
         ]}],
     "manual": ["Г. Удалите скобку → DRC в окне отказывается работать; верните."]},
    # проект 2
    {"project": "usb3v3", "lesson": "П2", "title": "Проект 2. USB-C → 3,3 В", "tasks": [
        {"key": "1", "title": "Схема", "required": True, "checks": [
            C("Схема как в проекте 2", p2_topology,
              "Сверьте с рисунком: свой 5.1 кОм на CC1 и на CC2, EN на VIN, 10 мкФ на входе и выходе."),
            C("Посадочные места по таблице", c_footprints(P2_TABLE, alt=P2_ALT), "«Назначить посад. места» (Assign Footprints) по таблице «Детали»."),
            ERC0,
        ]},
        {"key": "2", "title": "Плата", "required": True, "checks": [
            C("C1 и C2 не дальше 2 мм от выводов U1", p2_caps_near(2.0),
              "Поставьте конденсаторы первыми, вплотную к выводам 1 и 5 U1 (урок 10)."),
            C("Земля на B.Cu одним куском", c_zone_one_piece("GND", "B.Cu"), "Полигон GND снизу; что режет — наверх."),
            C("Не меньше 4 переходов земли у U1", c_gnd_vias_near(lambda p: _p2(p)[1], 4, 5.0),
              "Ctrl+Shift+X или переходы GND вокруг U1 (в пределах 5 мм)."),
            C("На шелкографии «3V3 max 0.25 A»", c_silk(r"0[.,]25\s*A", "«max 0.25 A»"),
              "Текст на слое F.Silkscreen: «3V3 max 0,25 A»."),
            DRC0, UNR0, PAR,
        ]}],
     "manual": ["Перемычка маски между выводами USB-C не меньше минимума завода (в DRC — раздел «Паяльная маска», Solder mask).",
                "Полярность LED1 видна на шелкографии.", "В ТЗ записано: ток до 0.25 А и почему."]},
    # урок 12, 13, проект 3
    {"project": "stm32min", "lesson": "12", "title": "Плата микроконтроллера", "tasks": [
        {"key": "А", "title": "Схема минимальной платы", "required": True, "checks": [
            C("Питание МК: VDD, VDDA, все VSS", s_supply, "VDD (1, 17) и VDDA (15) — на 3.3 В, VSS (14, 16, 32) — GND."),
            C("Развязка: 100 нФ на каждую пару, 10 мкФ, 1 мкФ на VDDA", s_decap_sch,
              "По 100 нФ на выводы 1, 17, 15; 10 мкФ на VDD; 1 мкФ на VDDA."),
            C("NRST — 100 нФ, BOOT0 — 10 кОм на землю", s_nrst_boot, "Вывод 4 — 100 нФ на GND, вывод 31 — 10 кОм на GND."),
            C("Разъём SWD: 3V3, SWDIO, SWCLK, NRST, GND", s_swd,
              "Conn_01x05: 3V3, SWDIO (PA13, 23), SWCLK (PA14, 24), NRST (4), GND."),
            C("Светодиод на выводе МК", s_led, "LED через резистор на свободный порт."),
            ERC0,
        ]},
        {"key": "Г", "title": "Развязка на плате", "required": True, "checks": [
            C("Каждый 100 нФ не дальше 5 мм от своего вывода", s_decap_place(5.0),
              "Расставьте конденсаторы первыми, у своих выводов (урок 10)."),
        ]},
        {"key": "В", "title": "Разводка кварца", "required": False, "checks": [
            C("Дорожки кварца короче 10 мм", s_xtal_tracks, "Кварц вплотную к выводам 2 и 3."),
        ]}],
     "manual": ["А. Номера выводов SWD сверены с распиновкой вашего отладчика.",
                "Б. CL1 = CL2 = 14 пФ (ближайший 15 пФ) — посчитано по формуле AN2867.",
                "В. Под дорожками кварца нет чужих дорожек; кусок земли подключён к ближайшему VSS."]},
    {"project": "stm32min", "lesson": "13", "title": "Свои правила DRC: запрет под кварцем", "tasks": [
        {"key": "Б", "title": "Запрет под кварцем", "required": True, "checks": [
            C("Область правил XTAL_KEEPOUT вокруг кварца", s_xtal_area,
              "Ctrl+Shift+K вокруг кварца, имя области XTAL_KEEPOUT."),
            C("Правило no_via_under_xtal", c_rule_text("no_via_under_xtal", "disallow via", "XTAL_KEEPOUT"),
              "Файл → Параметры платы → Особые правила (File → Board Setup → Custom Rules): правило из урока, «Проверить синтаксис правил» (Check Rule Syntax), OK."),
            C("Переходов под кварцем нет", c_rule_quiet("no_via_under_xtal"),
              "Уберите переход из области — DRC должен перестать жаловаться."),
        ]}],
     "manual": ["Б. Нарочно поставьте переход в область и убедитесь, что DRC его поймал."]},
    {"project": "stm32min", "lesson": "П3", "title": "Проект 3. Минимальная плата STM32", "tasks": [
        {"key": "1", "title": "Критерии готовности", "required": True, "checks": [
            ERC0, DRC0, UNR0, PAR,
            C("Каждый 100 нФ не дальше 5 мм от своего вывода", s_decap_place(5.0), "Урок 10, урок 12 Г."),
            C("USB-пара без переходов, разница длин ≤ 1 мм", s_usb_pair,
              "D+ и D− рядом, одной длины (Net Inspector), без смены слоя (урок 16)."),
            C("Контрольные точки 3V3, GND, NRST", c_testpoints(_p3_tp, "3V3, GND, NRST"),
              "В схему Connector:TestPoint на эти цепи, F8."),
        ]},
        {"key": "2", "title": "Кварц (если есть)", "required": False, "checks": [
            C("Дорожки кварца короче 10 мм", s_xtal_tracks, "Кварц вплотную к выводам 2 и 3."),
            C("Правило no_via_under_xtal молчит", c_rule_quiet("no_via_under_xtal"), "Урок 13 Б."),
        ]}],
     "manual": ["Номера выводов SWD сверены с отладчиком.", "Цепи USB названы USB_D+ и USB_D- (урок 16)."]},
    # урок 14 и проект 4
    {"project": "buck5v", "lesson": "14", "title": "Импульсный источник: горячая петля", "tasks": [
        {"key": "А", "title": "Расстановка по пяти шагам", "required": True, "checks": [
            C("Входной конденсатор не дальше 2 мм от VIN и GND", p4_cin_near(2.0),
              "Входной конденсатор — первым, вплотную к выводам 2 (VIN) и 1 (GND)."),
            C("Дорожка FB не ближе 1 мм к SW и катушке", p4_fb_away(1.0),
              "Делитель — у вывода FB; дорожку FB уведите от SW и L1."),
        ]},
        {"key": "Б", "title": "Ширина", "required": True, "checks": [
            C("VIN, VOUT, GND в классе шириной от 0.8 мм", c_power_class(_p4_power, 0.8),
              "Классы цепей (Net Classes): POWER 0.8 мм (2 А, +10 °C, калькулятор), шаблоны цепей → POWER."),
        ]}],
     "manual": ["А. Шаги SLYT614 шли по порядку; медь SW не больше, чем нужно для катушки.",
                "В. Площади горячей петли хорошего и плохого вариантов записаны."]},
    {"project": "buck5v", "lesson": "П4", "title": "Проект 4. Понижающий 12 → 5 В, 2 А", "tasks": [
        {"key": "1", "title": "Схема", "required": True, "checks": [
            C("Схема по техническому описанию, выход ≈ 5 В", p4_topology,
              "Таблица 9-2 технического описания: 10 мкФ + 220 нФ, 4 × 22 мкФ, 100 нФ BOOT, 1 мкФ VCC, делитель 100k/24.9k."),
            ERC0,
        ]},
        {"key": "2", "title": "Плата", "required": True, "checks": [
            C("Входной конденсатор не дальше 2 мм от VIN и GND", p4_cin_near(2.0), "Урок 14, шаг 1."),
            C("Дорожка FB не ближе 1 мм к SW и катушке", p4_fb_away(1.0), "Урок 14, шаг 4."),
            C("Силовые дорожки VIN, SW, VOUT от 0.8 мм", p4_power_tracks, "Класс POWER 0.8 мм; E → ширина."),
            C("Тепловые переходы под площадкой", p4_thermal,
              "Посадочное место …_ThermalVias или переходы GND на площадке 9."),
            C("Земля на B.Cu одним куском", c_zone_one_piece("GND", "B.Cu"), "Полигон GND снизу."),
            C("Контрольные точки VIN, VOUT, SW, GND", c_testpoints(_p4_tp, "VIN, VOUT, SW, GND"),
              "Connector:TestPoint на эти цепи; у SW — земля для щупа рядом."),
            DRC0, UNR0, PAR,
        ]}],
     "manual": ["Площадь петли «Cin — VIN — GND» измерена и сравнена с плохим вариантом.",
                "Первое включение — с ограничением тока 0.3 А."]},
]

