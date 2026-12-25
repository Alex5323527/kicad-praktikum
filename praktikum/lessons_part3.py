"""Автопроверка уроков 15–20 и проектов 5–7 (часть 3 курса). Без pcbnew.

Проекты узнаются по имени:
  stm32min-4l — уроки 15 и 16: четырёхслойная копия проекта 3;
  adc16       — урок 17, проект 5 (усилитель и АЦП ADS1115, смешанная плата);
  halfbridge  — урок 18, проекты 6 и 7 (полумост 24 В, ревью);
  buck5v      — урок 19 (контрольный список ревью, контрольные точки);
  blinky555   — урок 20 (проверка одной командой, набор заданий).

Что по файлам не проверить (площадь петли, сравнения, ответы ревьюеру), выводится
списком «проверьте сами».
"""
import math
import re

from . import sexpr
from .lessons import (C, Need, c_track_min, c_zone_one_piece, class_of, dist, need_pcb, need_sch, netclasses,
                      pad_gap, parse_value, point_pad_dist, same_value)
from .lessons_part2 import (DRC0, ERC0, PAR, UNR0, _between, _dru, _files, _gnd, _is_c, _is_r, _mcu, _nets,
                            _net_len, _one, _p4, _refs, c_power_class, c_testpoints, s_usb_pair)

# --- урок 15: стек и плоскости ----------------------------------------------------------------

KICAD_DEFAULT_DIEL = 0.480066  # толщина диэлектрика, которую KiCad ставит в новом 4-слойном стеке


def l15_stackup(prj):
    need_pcb(prj)
    setup = sexpr.kid(prj.board().root, "setup")
    st = sexpr.kid(setup, "stackup") if setup else None
    if st is None:
        return False, "стек не задан: Файл → Параметры платы → Структура платы → Структура платы (File → Board Setup → Board Stackup → Physical Stackup), 4 слоя"
    layers = sexpr.kids(st, "layer")
    cu = [x for x in layers if str(sexpr.val(x, "type", "")) == "copper"]
    diel = [float(sexpr.val(x, "thickness", 0)) for x in layers
            if str(sexpr.val(x, "type", "")) in ("core", "prepreg")]
    total = sum(float(sexpr.val(x, "thickness", 0)) for x in layers)
    bad = []
    if len(cu) != 4:
        bad.append(f"медных слоёв {len(cu)}, нужно 4")
    if not 1.5 <= total <= 1.7:
        bad.append(f"итог {total:.3f} мм, нужно 1.6 ± 0.1 мм")
    if diel and all(abs(d - KICAD_DEFAULT_DIEL) < 1e-4 for d in diel):
        bad.append("толщины диэлектриков — по умолчанию KiCad, а не по стеку завода")
    info = f"4 слоя, итог {total:.3f} мм, диэлектрики " + " / ".join(f"{d:g}" for d in diel)
    return (False, "; ".join(bad) + f" ({info})") if bad else (True, info)


def l15_planes(prj):
    need_pcb(prj)
    net, u, n = _mcu(prj)
    zs = [z for z in prj.board().zones if not z["keepout"]]
    bad = []
    if not any(z["net"] == n["16"] and "In1.Cu" in z["layers"] for z in zs):
        bad.append(f"нет зоны {n['16']} на In1.Cu (L2)")
    if not any(z["net"] == n["1"] and "In2.Cu" in z["layers"] for z in zs):
        bad.append(f"нет зоны {n['1']} на In2.Cu (L3)")
    if any(z["net"] == n["16"] and "B.Cu" in z["layers"] for z in zs):
        bad.append("прежняя земля на B.Cu не удалена")
    return (False, "; ".join(bad)) if bad else (True, f"L2 — {n['16']}, L3 — {n['1']}, на B.Cu заливки земли нет")


def l15_stitch(radius):
    def f(prj):
        need_pcb(prj)
        net, u, n = _mcu(prj)
        b = prj.board()
        gnd = [v for v in b.vias if v["net"] == n["16"]]
        sig = [v for v in b.vias if v["net"] not in (n["16"], n["1"], n["15"], "")]
        if not sig:
            return True, "сигнальных переходов нет"
        lone = [v for v in sig if not any(dist(v["pos"], g["pos"]) <= radius for g in gnd)]
        if lone:
            return False, f"без перехода земли ближе {radius:g} мм: " + \
                ", ".join(f"{v['net']} ({v['pos'][0]:.1f}, {v['pos'][1]:.1f})" for v in lone[:4])
        return True, f"у всех {len(sig)} сигнальных переходов рядом переход земли"
    return f


# --- урок 16: дифференциальная пара -----------------------------------------------------------

def l16_names_class(prj):
    net, u, n = _mcu(prj)
    dp, dm = n["22"] or "", n["21"] or ""
    bad = []
    if not dp.endswith("USB_D+") or not dm.endswith("USB_D-"):
        bad.append(f"цепи выводов 22 и 21 — {dp or 'нет'} и {dm or 'нет'}, нужно USB_D+ и USB_D-")
    if "USB" not in netclasses(prj.pro()):
        bad.append("нет класса цепей USB")
    else:
        miss = [x for x in (dp, dm) if x and class_of(prj.pro(), x) != "USB"]
        if miss:
            bad.append(f"не в классе USB: {', '.join(miss)}")
    return (False, "; ".join(bad)) if bad else (True, f"{dp}, {dm} — в классе USB")


def l16_over_l2(prj):
    need_pcb(prj)
    net, u, n = _mcu(prj)
    tr = [t for t in prj.board().tracks if t["net"] in (n["21"], n["22"])]
    if not tr:
        return None, "пара ещё не разведена"
    layers = sorted({t["layer"] for t in tr})
    if layers != ["F.Cu"]:
        return False, f"пара на слоях {', '.join(layers)}: ведите её по F.Cu, над землёй L2"
    if not any(z["net"] == n["16"] and "In1.Cu" in z["layers"] for z in prj.board().zones):
        return False, "пара на F.Cu, но на In1.Cu нет земли под ней"
    return True, "пара на F.Cu над землёй L2"


def l16_skew_rule(prj):
    text = _dru(prj)
    return (True, "правило с ограничением skew есть") if re.search(r"\(constraint\s+skew", text) else \
        (False, "в файле правил нет (constraint skew …)")


# --- урок 17 и проект 5: смешанная плата -------------------------------------------------------

def _p5(prj):
    need_sch(prj)
    net = prj.net()
    u1 = _one(net, lambda p: p.startswith("TLV9062"), "Amplifier_Operational:TLV9062xD")
    u2 = _one(net, lambda p: p.startswith("ADS1115"), "Analog_ADC:ADS1115IDGS")
    n = {"out": net.net_of(u1, "1"), "inv": net.net_of(u1, "2"), "noninv": net.net_of(u1, "3"),
         "vplus": net.net_of(u1, "8"), "gnd": net.net_of(u2, "3"), "vdd": net.net_of(u2, "8"),
         "sda": net.net_of(u2, "9"), "scl": net.net_of(u2, "10"), "ain0": net.net_of(u2, "4"),
         "ain1": net.net_of(u2, "5")}
    return net, u1, u2, n


def p5_topology(prj):
    net, u1, u2, n = _p5(prj)
    bad = []
    rf = _between(net, _is_r, n["out"], n["inv"]) if n["out"] and n["inv"] else []
    rg = [r for r in _refs(net, _is_r) if n["inv"] in _nets(net, r) and r not in rf and len(_nets(net, r)) == 2]
    if not rf or not rg:
        bad.append("нет делителя обратной связи у ОУ A (выход 1 → вход 2 → опора)")
    else:
        a, b = parse_value(net.comps[rf[0]]["value"]), parse_value(net.comps[rg[0]]["value"])
        if not a or not b or not 19.5 <= 1 + a / b <= 20.5:
            bad.append(f"усиление 1 + {rf[0]}/{rg[0]} = {1 + a / b:.1f}, нужно 20" if a and b else "нет номиналов делителя")
    for k, pin in (("sda", "SDA"), ("scl", "SCL")):
        if not n[k] or not _between(net, _is_r, n[k], n["vdd"]):
            bad.append(f"нет подтяжки {pin} к VDD")
    if not n["ain0"] or not n["ain1"]:
        bad.append("AIN0 и AIN1 должны быть подключены (дифференциальный вход)")
    if not _refs(net, lambda p: p.startswith("LM4040")):
        bad.append("нет опоры LM4040-2.5")
    return (False, "; ".join(bad)) if bad else (True, "усиление 20, подтяжки I²C, вход AIN0–AIN1, опора 2.5 В")


def p5_decap(limit):
    def f(prj):
        need_pcb(prj)
        net, u1, u2, n = _p5(prj)
        b = prj.board()
        out, bad = [], []
        for u in (u1, u2):
            pp = b.pad(u, "8")
            if pp is None:
                raise Need(f"{u} ещё нет на плате")
            caps = _between(net, _is_c, pp["net"], n["gnd"], 100e-9)
            gaps = [(min(pad_gap(p, pp) for p in b.fp(c)["pads"] if p["net"] == pp["net"]), c) for c in caps if b.fp(c)]
            if not gaps:
                bad.append(f"у {u} нет 100 нФ на плате")
                continue
            d, c = min(gaps)
            out.append(f"{c} — {d:.1f} мм до {u}")
            if d > limit:
                bad.append(f"{c} в {d:.1f} мм от вывода 8 {u}")
        return (False, "; ".join(bad) + f" (нужно ≤ {limit:g})") if bad else (True, ", ".join(out))
    return f


def _boundary(prj):
    """Граница зон: самая длинная линия на User.Comments → (a, b)."""
    segs = []
    for kind in ("gr_line", "gr_poly"):
        for g in sexpr.kids(prj.board().root, kind):
            if str(sexpr.val(g, "layer", "")) not in ("User.Comments", "Cmts.User"):
                continue
            pts = [(float(x[1]), float(x[2])) for x in sexpr.walk(g, "xy")]
            if kind == "gr_line":
                pts = [sexpr.xy(g, "start")[:2], sexpr.xy(g, "end")[:2]]
            segs += list(zip(pts, pts[1:]))
    if not segs:
        raise Need("границы зон на слое User.Comments ещё нет")
    return max(segs, key=lambda s: dist(*s))


def _side(pt, ab):
    """Знаковое расстояние от точки до прямой ab, мм."""
    (ax, ay), (bx, by) = ab
    L = math.hypot(bx - ax, by - ay) or 1.0
    return ((bx - ax) * (pt[1] - ay) - (by - ay) * (pt[0] - ax)) / L


def _zones(prj):
    net, u1, u2, n = _p5(prj)
    b = prj.board()
    f1 = b.fp(u1)
    if f1 is None:
        raise Need(f"{u1} ещё нет на плате")
    ab = _boundary(prj)
    s = 1 if _side(f1["pos"], ab) > 0 else -1  # аналоговая сторона — где ОУ
    return net, u1, u2, n, b, ab, s


def p5_border(prj):
    need_pcb(prj)
    _boundary(prj)
    return True, "граница зон нарисована на User.Comments"


def p5_digital(prj):
    need_pcb(prj)
    net, u1, u2, n, b, ab, s = _zones(prj)
    tr = [t for t in b.tracks if t["net"] in (n["sda"], n["scl"])]
    if not tr:
        return None, "дорожек I²C ещё нет"
    deep = [t for t in tr for p in (t["a"], t["b"]) if s * _side(p, ab) > 1.0]
    if deep:
        return False, f"дорожки I²C заходят в аналоговую зону: {len(deep)} отрезков ({deep[0]['net']})"
    return True, "дорожки I²C только в цифровой зоне"


def p5_adc_border(prj):
    need_pcb(prj)
    net, u1, u2, n, b, ab, s = _zones(prj)
    f2 = b.fp(u2)
    if f2 is None:
        raise Need(f"{u2} ещё нет на плате")
    d = abs(_side(f2["pos"], ab))
    return (d <= 4.0), f"{u2} в {d:.1f} мм от границы" + ("" if d <= 4 else " (поставьте на границу, ≤ 4 мм)")


def p5_input_side(prj):
    need_pcb(prj)
    net, u1, u2, n, b, ab, s = _zones(prj)
    conns = [r for r in _refs(net, lambda p: p.startswith("Conn")) if not (_nets(net, r) & {n["sda"], n["scl"]})]
    if not conns:
        return False, "нет входного разъёма (разъём без SDA и SCL)"
    fp = b.fp(conns[0])
    if fp is None:
        raise Need(f"{conns[0]} ещё нет на плате")
    ok = s * _side(fp["pos"], ab) > 0
    return ok, f"{conns[0]} в {'аналоговой' if ok else 'цифровой'} зоне"


def p5_inputs_short(prj):
    need_pcb(prj)
    net, u1, u2, n = _p5(prj)
    b = prj.board()
    lens = {pin: _net_len(b, n[k]) for k, pin in (("noninv", "3"), ("inv", "2")) if n[k]}
    if not any(lens.values()):
        return None, "входные цепи ОУ ещё не разведены"
    long = [f"вывод {p}: {x:.1f} мм" for p, x in lens.items() if x >= 10]
    msg = ", ".join(f"вывод {p} — {x:.1f} мм" for p, x in lens.items())
    return (False, "длинные входные цепи: " + ", ".join(long)) if long else (True, msg)


def p5_adc_gnd(prj):
    need_pcb(prj)
    net, u1, u2, n = _p5(prj)
    pg = prj.board().pad(u2, "3")
    if pg is None:
        raise Need(f"{u2} ещё нет на плате")
    vs = [v for v in prj.board().vias if v["net"] == pg["net"] and point_pad_dist(v["pos"], pg) <= 2.0]
    return (bool(vs)), (f"переход земли у вывода 3 {u2}" if vs else f"нет перехода GND ближе 2 мм к выводу 3 {u2}")


# --- урок 18 и проект 6: полумост ---------------------------------------------------------------

def _p6(prj):
    need_sch(prj)
    net = prj.net()
    qs = _refs(net, lambda p: p.startswith("IRF540"))
    if len(qs) < 2:
        raise Need("в схеме нет двух Transistor_FET:IRF540N")
    ud = _one(net, lambda p: p.startswith("IR2184"), "Driver_FET:IR2184")
    ina = _one(net, lambda p: p.startswith("INA181"), "Amplifier_Current:INA181")
    sw = net.net_of(ud, "6")
    qh = next((q for q in qs if net.net_of(q, "3") == sw), None)
    ql = next((q for q in qs if net.net_of(q, "2") == sw and q != qh), None)
    rsh = [r for r in _refs(net, _is_r) if same_value(net.comps[r]["value"], 0.05)]
    n = {"sw": sw, "ho": net.net_of(ud, "7"), "lo": net.net_of(ud, "4"), "vb": net.net_of(ud, "8"),
         "vcc": net.net_of(ud, "5"), "com": net.net_of(ud, "3"), "isen": net.net_of(ina, "1"),
         "inp": net.net_of(ina, "3"), "inn": net.net_of(ina, "4"),
         "vbus": net.net_of(qh, "2") if qh else None}
    return net, qh, ql, ud, ina, (rsh[0] if rsh else None), n


def _gate(net, gate_net, drv_net):
    """Затвор подключён к выходу драйвера напрямую или через резистор."""
    return gate_net == drv_net or any(_nets(net, r) == {gate_net, drv_net} for r in _refs(net, _is_r))


def p6_topology(prj):
    net, qh, ql, ud, ina, rsh, n = _p6(prj)
    bad = []
    if not qh or not ql:
        bad.append("ключи не в полумост: исток Qh и сток Ql — на VS драйвера (вывод 6)")
    else:
        if not _gate(net, net.net_of(qh, "1"), n["ho"]):
            bad.append("затвор Qh не от HO (вывод 7)")
        if not _gate(net, net.net_of(ql, "1"), n["lo"]):
            bad.append("затвор Ql не от LO (вывод 4)")
        if not rsh or net.net_of(ql, "3") not in _nets(net, rsh):
            bad.append("исток Ql не идёт на шунт 0.05 Ом")
    if rsh and {n["inp"], n["inn"]} != _nets(net, rsh):
        bad.append("входы INA181 (3, 4) не на выводах шунта")
    if not _between(net, _is_c, n["vb"], n["sw"]):
        bad.append("нет бутстрепного конденсатора VB–VS")
    if not _between(net, lambda p: p.startswith("D"), n["vcc"], n["vb"]):
        bad.append("нет бутстрепного диода VCC → VB")
    return (False, "; ".join(bad)) if bad else (True, "полумост, бутстреп, шунт и INA181 по схеме проекта 6")


def p6_near(what, a_fn, b_fn, limit):
    def f(prj):
        need_pcb(prj)
        b = prj.board()
        a, bs = a_fn(prj), b_fn(prj)
        fa = b.fp(a)
        if fa is None:
            raise Need(f"{a} ещё нет на плате")
        ds = []
        for r in bs:
            fr = b.fp(r)
            if fr is None:
                raise Need(f"{r} ещё нет на плате")
            ds.append((dist(fa["pos"], fr["pos"]), r))
        far = [f"{r} — {d:.1f} мм" for d, r in ds if d > limit]
        msg = f"{what}: " + ", ".join(f"{r} {d:.1f} мм" for d, r in ds)
        return (False, msg + f" (нужно ≤ {limit:g}, между центрами)") if far else (True, msg)
    return f


def _kelvin_chain(b, start_pad, net, stop_pads, own):
    """Путь дорожек от площадки start_pad до одной из stop_pads: (длина, причина ошибки или None)."""
    segs = [t for t in b.tracks if t["net"] == net]
    on = lambda pt, p: point_pad_dist(pt, p) <= 0.01  # noqa: E731
    others = [p for fp in b.fps if fp["ref"] not in own for p in fp["pads"] if p["net"] == net]
    todo = [(s, s["a"] if on(s["a"], start_pad) else s["b"]) for s in segs
            if on(s["a"], start_pad) or on(s["b"], start_pad)]
    seen, total = set(), 0.0
    while todo:
        s, entry = todo.pop()
        if id(s) in seen:
            continue
        seen.add(id(s))
        total += s["len"]
        far = s["b"] if entry == s["a"] else s["a"]
        if any(on(far, p) for p in stop_pads):
            return total, None
        if any(on(far, p) for p in others):
            return total, "отвод касается чужой площадки (силовой меди)"
        todo += [(t, far) for t in segs if id(t) not in seen and (dist(t["a"], far) < 1e-3 or dist(t["b"], far) < 1e-3)]
    return total, ("отвода нет" if not seen else "отвод не доходит до шунта")


def p6_kelvin(prj):
    need_pcb(prj)
    net, qh, ql, ud, ina, rsh, n = _p6(prj)
    if not rsh:
        return False, "нет шунта 0.05 Ом"
    b = prj.board()
    fs = b.fp(rsh)
    if fs is None or b.fp(ina) is None:
        raise Need(f"{rsh} или {ina} ещё нет на плате")
    res = {}
    for pin, key in (("3", "inp"), ("4", "inn")):
        pp = b.pad(ina, pin)
        stops = [p for p in fs["pads"] if p["net"] == n[key]]
        length, err = _kelvin_chain(b, pp, n[key], stops, {ina, rsh})
        if err:
            return False, f"вывод {pin} {ina}: {err}"
        res[pin] = length
    d = abs(res["3"] - res["4"])
    msg = f"отводы: IN+ {res['3']:.1f} мм, IN− {res['4']:.1f} мм"
    return (d < 1.0), msg + ("" if d < 1.0 else f", разница {d:.1f} мм (нужно < 1)")


def p6_hv_classes(need_creepage):
    def f(prj):
        net, qh, ql, ud, ina, rsh, n = _p6(prj)
        cls = netclasses(prj.pro())
        bad = []
        if "HV_FLOAT" not in cls:
            bad.append("нет класса HV_FLOAT")
        else:
            miss = [x for x in (n["sw"], n["vb"], n["ho"]) if x and class_of(prj.pro(), x) != "HV_FLOAT"]
            if miss:
                bad.append("не в классе HV_FLOAT: " + ", ".join(miss))
        if need_creepage:
            text = _dru(prj)
            if not re.search(r"\(constraint\s+creepage", text):
                bad.append("в файле правил нет (constraint creepage …)")
            if not re.search(r"\(constraint\s+clearance[^)]*\)[\s\S]*?HV", text) and \
                    not re.search(r"HV[\s\S]*?\(constraint\s+clearance", text):
                bad.append("нет правила зазора для HV")
        return (False, "; ".join(bad)) if bad else (True, "классы и правила высокого напряжения заданы")
    return f


def _p6_power(prj):
    net, qh, ql, ud, ina, rsh, n = _p6(prj)
    return [x for x in (n["vbus"], n["sw"]) if x]


def _p6_tp(prj):
    net, qh, ql, ud, ina, rsh, n = _p6(prj)
    return {"SW": n["sw"], "GATE_H": net.net_of(qh, "1") if qh else n["ho"],
            "GATE_L": net.net_of(ql, "1") if ql else n["lo"], "ISEN": n["isen"], "GND": n["inn"]}


def p6_power_tracks(prj):
    return c_track_min(0.8, set(_p6_power(prj)), "дорожки +24 В и SW")(prj)


def p7_spec(prj):
    files = _files(prj, ["constraint_spec*.yaml", "constraint_spec*.yml"], depth=1)
    if not files:
        return False, "нет constraint_spec.yaml в папке проекта (шаблон — 04_prompt/constraint_spec.template.yaml)"
    text = files[0].read_text(encoding="utf-8", errors="replace")
    bad = []
    for key in ("hot_loops", "kelvin", "decoupling", "net_classes"):
        m = re.search(rf"^{key}:\s*(\S.*)?$", text, re.M)
        if not m:
            bad.append(f"нет раздела {key}")
            continue
        after = text[m.end():m.end() + 400]
        inline = (m.group(1) or "").split("#")[0].strip()
        if inline in ("[]", "{}") or (not inline and not re.match(r"\s*\n\s+\S", after)):
            bad.append(f"раздел {key} пустой")
    return (False, f"{files[0].name}: " + "; ".join(bad)) if bad else (True, f"{files[0].name}: петли, Кельвин, развязка, классы")


# --- урок 19: ревью проекта 4 ------------------------------------------------------------------

def l19_review(prj):
    files = _files(prj, ["REVIEW_*.md", "REVIEW*.md"], depth=1)
    if not files:
        return False, "нет файла REVIEW_<дата>.md в папке проекта"
    text = files[0].read_text(encoding="utf-8", errors="replace")
    # отметки ✓/✗/? (принимаются и похожие символы ✔/✘) или флажки [x]/[ ]
    marks = [ln for ln in text.splitlines() if re.search(r"[✓✔✗✘?]|\[[xX ]\]", ln)]
    if len(marks) < 10:
        return False, f"{files[0].name}: отмеченных пунктов {len(marks)} (пройдите весь контрольный список)"
    return True, f"{files[0].name}: отмеченных пунктов {len(marks)}"


def l19_tp_ground(limit):
    def f(prj):
        need_pcb(prj)
        need_sch(prj)
        net = prj.net()
        b = prj.board()
        tps = _refs(net, lambda p: p.startswith("TestPoint"))
        if not tps:
            return False, "контрольных точек нет"
        gnd_pts = [p["pos"] for fp in b.fps for p in fp["pads"] if _gnd(p["net"])] + \
                  [v["pos"] for v in b.vias if _gnd(v["net"])]
        bad = []
        for r in tps:
            fp = b.fp(r)
            if fp is None or all(_gnd(p["net"]) for p in fp["pads"]):
                continue
            d = min((dist(fp["pos"], g) for g in gnd_pts), default=None)
            if d is None or d > limit:
                bad.append(f"{r}" + ("" if d is None else f" ({d:.1f} мм)"))
        return (False, f"нет земли ближе {limit:g} мм у: " + ", ".join(bad)) if bad else \
            (True, f"у каждой контрольной точки земля ближе {limit:g} мм")
    return f


# --- урок 20: проверка одной командой, набор заданий ---------------------------------------

def l20_check_cmd(prj):
    files = _files(prj, ["check.cmd", "check.bat", "check.ps1", "check.sh"], depth=0)
    if not files:
        return False, "нет check.cmd в папке проекта"
    text = files[0].read_text(encoding="utf-8", errors="replace")
    need = {"kicad-cli": "kicad-cli", "sch erc": r"sch\s+erc", "pcb drc": r"pcb\s+drc",
            "--schematic-parity": "--schematic-parity", "--refill-zones": "--refill-zones",
            "--exit-code-violations": "--exit-code-violations"}
    miss = [k for k, rx in need.items() if not re.search(rx, text)]
    return (False, f"в {files[0].name} нет: {', '.join(miss)}") if miss else \
        (True, f"{files[0].name}: ERC и DRC с паритетом, заливкой и кодом возврата")


def l20_jobset(prj):
    files = _files(prj, ["*.kicad_jobset"], depth=1)
    if not files:
        return False, "нет набора заданий (*.kicad_jobset): Файл → Новый файл списка заданий (File → New Jobset File) в окне проекта"
    text = files[0].read_text(encoding="utf-8", errors="replace")
    need = {"Gerber": "pcb_export_gerbers", "сверловка": "pcb_export_drill", "BOM": "sch_export_bom",
            "PDF схемы": "sch_export_plot_pdf"}
    miss = [k for k, t in need.items() if t not in text]
    return (False, f"в {files[0].name} нет заданий: {', '.join(miss)}") if miss else \
        (True, f"{files[0].name}: Gerber, сверловка, BOM, PDF схемы")


# --- описание уроков --------------------------------------------------------------------------

PART3 = [
    {"project": "stm32min-4l", "lesson": "15", "title": "Четыре слоя и стек платы", "tasks": [
        {"key": "А", "title": "Стек в KiCad", "required": True, "checks": [
            C("Стек: 4 слоя по заводу, итог 1.6 ± 0.1 мм", l15_stackup,
              "Файл → Параметры платы → Структура платы (File → Board Setup → Physical Stackup): 4 слоя, толщины JLC04161H-7628 (препрег 0.2104 мм, сердцевина 1.065)."),
        ]},
        {"key": "Б", "title": "Перевести проект 3 на 4 слоя", "required": True, "checks": [
            C("L2 — земля, L3 — питание, снизу заливки нет", l15_planes,
              "Зона GND на In1.Cu, зона 3V3 на In2.Cu; прежнюю зону GND на B.Cu удалите."),
            C("L2 без разрезов", c_zone_one_piece("GND", "In1.Cu"), "На In1.Cu — ни одной дорожки."),
            C("У каждого сигнального перехода рядом переход земли", l15_stitch(3.0),
              "Ctrl+Shift+X или переход GND не дальше 3 мм от сигнального."),
            DRC0,
        ]}],
     "manual": ["А. Каждая толщина сверена со страницей завода.",
                "В. Записаны для 2 и 4 слоёв: переходы, длина дорожек снизу, куски земли."]},
    {"project": "stm32min-4l", "lesson": "16", "title": "Импеданс и дифференциальные пары", "tasks": [
        {"key": "А", "title": "Пара", "required": True, "checks": [
            C("Цепи USB_D+/USB_D- в классе USB", l16_names_class,
              "Метки USB_D+ и USB_D- в схеме, F8; Классы цепей (Net Classes): класс USB, шаблон USB_D*."),
            C("Пара на F.Cu над землёй L2", l16_over_l2, "Ведите пару клавишей 6 по верхнему слою."),
        ]},
        {"key": "В", "title": "Перекос", "required": True, "checks": [
            C("Без переходов, разница длин ≤ 1 мм", s_usb_pair, "Панель «Инспектор цепей» (Вид → Панели → Инспектор цепей; View → Panels → Net Inspector); подгонка клавишей 9."),
        ]},
        {"key": "Г", "title": "Правило длины", "required": False, "checks": [
            C("Своё правило перекоса", l16_skew_rule, "Особые правила (Custom Rules): (constraint skew (max 1mm)) для пары."),
        ]}],
     "manual": ["Б. Записаны ширина по KiCad (профиль USB_90) и по калькулятору JLCPCB и разница."]},
    {"project": "adc16", "lesson": "17", "title": "Смешанные платы", "tasks": [
        {"key": "А", "title": "Зоны на плате", "required": True, "checks": [
            C("Граница зон на User.Comments", p5_border, "Линия на слое User.Comments между аналоговой и цифровой зонами."),
            C("Дорожки I²C не заходят в аналоговую зону", p5_digital,
              "SDA и SCL — только по цифровую сторону границы."),
            C("ADS1115 на границе зон", p5_adc_border, "Центр АЦП не дальше 4 мм от линии границы."),
            C("Входной разъём в аналоговой зоне", p5_input_side, "Разъём входа — на стороне ОУ."),
        ]},
        {"key": "Б", "title": "Земля АЦП", "required": True, "checks": [
            C("Переход земли у вывода GND АЦП", p5_adc_gnd, "Переход GND не дальше 2 мм от вывода 3 ADS1115."),
        ]}],
     "manual": ["В. Шаг 38 мкВ, всплеск 0.1 В — в 2600 раз больше шага."]},
    {"project": "adc16", "lesson": "П5", "title": "Проект 5. Усилитель датчика и 16-разрядный АЦП", "tasks": [
        {"key": "1", "title": "Схема", "required": True, "checks": [
            C("Схема проекта 5: усиление 20, подтяжки, опора", p5_topology,
              "R2/R1 = 19 кОм / 1 кОм; 10 кОм с SDA и SCL на VDD; LM4040 — опора 2.5 В."),
            ERC0,
        ]},
        {"key": "2", "title": "Плата", "required": True, "checks": [
            C("Дорожки I²C не заходят в аналоговую зону", p5_digital, "Урок 17 А."),
            C("ADS1115 на границе зон", p5_adc_border, "Урок 17 А."),
            C("Переход земли у вывода GND АЦП", p5_adc_gnd, "Урок 17 Б."),
            C("Входные цепи ОУ короче 10 мм", p5_inputs_short, "Резисторы входа и обратной связи — у выводов 2 и 3."),
            C("100 нФ у U1 и U2 не дальше 5 мм", p5_decap(5.0), "Развязка — первой (урок 10)."),
            DRC0, UNR0, PAR,
        ]}],
     "manual": ["VREF идёт отдельной дорожкой к AIN1 и к опорному входу усилителя, конденсатор у каждого.",
                "Ревью L1 + L2 (урок 19)."]},
    {"project": "halfbridge", "lesson": "18", "title": "Силовая электроника и высокое напряжение", "tasks": [
        {"key": "Б", "title": "Кельвин", "required": True, "checks": [
            C("Отводы шунта только от его площадок, длины равны", p6_kelvin,
              "Дорожки от выводов 3 и 4 INA181 прямо к площадкам шунта, парой, без касания силовой меди."),
            C("INA181 не дальше 15 мм от шунта", p6_near("INA181 — шунт", lambda p: _p6(p)[4],
                                                       lambda p: [_p6(p)[5]], 15.0), "Усилитель — рядом с шунтом."),
        ]},
        {"key": "В", "title": "Правила высокого напряжения", "required": True, "checks": [
            C("Классы HV_FLOAT, правила зазора и creepage", p6_hv_classes(True),
              "Классы цепей (Net Classes): HV_FLOAT для SW, VB, HO; особые правила (Custom Rules): clearance и creepage для HV."),
        ]}],
     "manual": ["А. Площади петли «C_HF — Qh — Ql» хорошего и плохого вариантов записаны.",
                "В. DRC подсветил путь утечки, когда цепи нарочно сблизили.",
                "Г. Зазоры для 24 В и 325 В из калькулятора «Электрический зазор» (Electrical Spacing) записаны."]},
    {"project": "halfbridge", "lesson": "П6", "title": "Проект 6. Полумост 24 В с датчиком тока", "tasks": [
        {"key": "1", "title": "Схема", "required": True, "checks": [
            C("Схема проекта 6", p6_topology, "Сверьте с блок-схемой: HO → Qh, LO → Ql, бутстреп, шунт, INA181."),
            ERC0,
        ]},
        {"key": "2", "title": "Плата", "required": True, "checks": [
            C("Драйвер не дальше 20 мм от ключей", p6_near("драйвер — ключи", lambda p: _p6(p)[3],
                                                         lambda p: [x for x in _p6(p)[1:3] if x], 20.0),
              "Драйвер рядом с ключами, затвор и возврат — рядом."),
            C("INA181 не дальше 15 мм от шунта", p6_near("INA181 — шунт", lambda p: _p6(p)[4],
                                                       lambda p: [_p6(p)[5]], 15.0), "Урок 18 Б."),
            C("Отводы Кельвина равной длины", p6_kelvin, "Урок 18 Б."),
            C("Силовые дорожки от 0.8 мм", p6_power_tracks, "Класс POWER 0.8 мм (2 А, урок 14)."),
            C("+24 В и SW в классе шириной от 0.8 мм", c_power_class(_p6_power, 0.8), "Классы цепей (Net Classes): POWER."),
            C("Класс HV_FLOAT", p6_hv_classes(False), "SW, VB, HO — в HV_FLOAT (для тренировки правил)."),
            C("Контрольные точки SW, GATE_H, GATE_L, ISEN, GND", c_testpoints(_p6_tp, "SW, GATE_H, GATE_L, ISEN, GND"),
              "Connector:TestPoint на эти цепи."),
            DRC0, UNR0, PAR,
        ]}],
     "manual": ["Площадь петли записана и меньше, чем в нарочно плохом варианте.",
                "Звезда силовой земли у минуса C_bulk.", "Ревью L1 + L2 + L3 — с человеком."]},
    {"project": "halfbridge", "lesson": "П7", "title": "Проект 7. Ревью и ИИ-помощник", "tasks": [
        {"key": "1", "title": "Спецификация", "required": True, "checks": [
            C("constraint_spec.yaml заполнен", p7_spec,
              "Скопируйте шаблон в папку проекта, заполните hot_loops, kelvin, decoupling, net_classes."),
        ]}],
     "manual": ["Таблица сравнения ручной и автоматической разводки заполнена, у каждой цифры — способ измерения.",
                "Каждая находка ревьюера разобрана.", "Список «всегда проверяю руками» записан в журнал ошибок.",
                "Разведённость проверена DRC с паритетом, а не сообщением автомата."]},
    {"project": "buck5v", "lesson": "19", "title": "ЭМС, технологичность и ревью", "tasks": [
        {"key": "А", "title": "Контрольный список", "required": True, "checks": [
            C("Файл ревью REVIEW_<дата>.md", l19_review, "Пункт контрольного списка, ✓/✗/?, что исправлено."),
        ]},
        {"key": "В", "title": "Контрольные точки", "required": True, "checks": [
            C("Контрольные точки VIN, VOUT, SW, GND", c_testpoints(lambda p: {k: v for k, v in
                                                                             (("VIN", _p4(p)[2]["vin"]),
                                                                              ("VOUT", _p4(p)[2]["vout"]),
                                                                              ("SW", _p4(p)[2]["sw"]),
                                                                              ("GND", _p4(p)[2]["gnd"]))},
                                                              "VIN, VOUT, SW, GND"),
              "Connector:TestPoint на эти цепи."),
            C("У каждой точки земля ближе 10 мм", l19_tp_ground(10.0), "Площадка или переход GND рядом с точкой."),
        ]}],
     "manual": ["Б. Конденсаторы 470–1000 пФ у разъёма, земля широкая.", "Г. Внешнее ревью разобрано."]},
    {"project": "blinky555", "lesson": "20", "title": "Автоматизация: скрипты, автотрассировка, ИИ", "tasks": [
        {"key": "А", "title": "Проверка одной командой", "required": True, "checks": [
            C("check.cmd: ERC и DRC с паритетом, заливкой и кодом возврата", l20_check_cmd,
              "kicad-cli sch erc … и kicad-cli pcb drc --schematic-parity --refill-zones --exit-code-violations."),
        ]},
        {"key": "Б", "title": "Набор заданий", "required": True, "checks": [
            C("Список заданий (jobset): Gerber, сверловка, BOM, PDF схемы", l20_jobset, "Окно проекта → Файл → Новый файл списка заданий (File → New Jobset File)."),
        ]}],
     "manual": ["А. На сломанной плате код возврата не 0.", "Б. Все файлы появились одним запуском.",
                "В. Записано, что автотрассировщик сделал хуже (на копии проекта 3)."]},
]
