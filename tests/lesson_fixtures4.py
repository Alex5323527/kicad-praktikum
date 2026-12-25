"""Эталоны уроков 21–39 (части 4–5) для самопроверки. Запускается через lesson_fixtures.py.

Каждый эталон — проект, каким его оставил бы ученик после урока: файлы шаблона, архива,
Git, форматок, выпуска и т. д. Плохой вариант для сравнения — обычный эталон из
lesson_fixtures.py, где этих файлов нет.
"""
import copy
import json
import os
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path

import lesson_fixtures as F
from lesson_fixtures import Q, sexpr, uid

KCLI = str(F.kicad_cli())


def _commit_log(n):
    zero = "0" * 40
    lines, prev = [], zero
    for i in range(n):
        h = f"{i + 1:040x}"
        lines.append(f"{prev} {h} Student <student@example.invalid> 1764500000 +0300\t"
                     f"commit{' (initial)' if i == 0 else ''}: шаг {i + 1}")
        prev = h
    return "\n".join(lines) + "\n", prev


def blinky_l4(folder, variant="ok"):
    """blinky555 после уроков 21–39: шаблон, архив, Git с меткой, модель NE555, STEP, переменные,
    набор заданий, форматки, IPC-2581, fab/rev_A, протокол запуска, CHANGELOG."""
    folder = Path(folder)
    pcb = F.blinky555(folder, "ok")
    name = "blinky555"
    sch = folder / f"{name}.kicad_sch"
    root = sexpr.load(sch)
    for s in sexpr.kids(root, "symbol"):
        if sexpr.prop(s, "Reference") == "U1":
            i = next(k for k, x in enumerate(s) if isinstance(x, list) and x[0] == "pin")
            for k, v in (("Sim.Device", "SUBCKT"), ("Sim.Library", "NE555.lib"), ("Sim.Name", "NE555"),
                         ("Sim.Pins", "1=1 2=2 3=3 4=4 5=5 6=6 7=7 8=8")):
                s.insert(i, F._prop(k, v, (0, 0), hide=True))
    tb = sexpr.kid(root, "title_block")
    tb += [["company", Q("Кружок радиолюбителей")], ["comment", "1", Q("АБВГ.123456.001 Э3")],
           ["comment", "2", Q("Иванов")]]
    end = next(k for k, x in enumerate(root) if isinstance(x, list) and x[0] == "sheet_instances")
    root[end:end] = [F.sch_text("blinky555 v${VERSION}", (50.8, 170)), F.sch_text(".tran 1m 5", (50.8, 175))]
    sch.write_text(sexpr.dumps(root) + "\n", encoding="utf-8")
    # плата: строка ревизии на шелкографии
    b = sexpr.load(pcb)
    t = next(x for x in sexpr.kids(b, "gr_text"))
    t2 = copy.deepcopy(t)
    t2[1] = Q("v${VERSION} rev ${REVISION} ${ISSUE_DATE}")
    for k, x in enumerate(t2):
        if isinstance(x, list) and x[0] == "at":
            t2[k] = ["at", "127", "102", "0"]
        if isinstance(x, list) and x[0] == "uuid":
            t2[k] = ["uuid", uid()]
    b.append(t2)
    pcb.write_text(sexpr.dumps(b) + "\n", encoding="utf-8")
    # настройки проекта
    pro_f = folder / f"{name}.kicad_pro"
    pro = json.loads(pro_f.read_text(encoding="utf-8"))
    pro["text_variables"] = {"VERSION": "1.1"}
    pro.setdefault("schematic", {})["page_layout_descr_file"] = "${KICAD10_TEMPLATE_DIR}/gost_landscape.kicad_wks"
    pro.setdefault("pcbnew", {})["page_layout_descr_file"] = "my.kicad_wks"
    pro_f.write_text(json.dumps(pro, indent=2), encoding="utf-8")
    # файлы уроков
    (folder / "NE555.lib").write_text("* NE555 macromodel\n.subckt NE555 1 2 3 4 5 6 7 8\n.ends NE555\n", encoding="utf-8")
    (folder / f"{name}.step").write_text("ISO-10303-21;\nHEADER;\nENDSEC;\nEND-ISO-10303-21;\n", encoding="utf-8")
    (folder / f"{name}.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    wks = (F.share_dir() / "template" / "pagelayout_default.kicad_wks").read_text(encoding="utf-8")
    (folder / "my.kicad_wks").write_text(wks.replace(")\n", ")\n", 1).rstrip()[:-1] +
                                         '  (tbtext "rev ${REVISION}" (name "rev") (pos 30 10))\n)\n', encoding="utf-8")
    with zipfile.ZipFile(folder / f"{name}.zip", "w") as z:
        for ext in ("kicad_pro", "kicad_pcb", "kicad_sch"):
            z.write(folder / f"{name}.{ext}", f"{name}.{ext}")
    git = folder / ".git"
    (git / "logs").mkdir(parents=True)
    (git / "refs" / "tags").mkdir(parents=True)
    log, last = _commit_log(3)
    (git / "logs" / "HEAD").write_text(log, encoding="utf-8")
    (git / "refs" / "tags" / "rev_A").write_text(last + "\n", encoding="utf-8")
    subprocess.run([KCLI, "pcb", "export", "ipc2581", "-o", str(folder / f"{name}-ipc2581.xml"), str(pcb)],
                   check=True, capture_output=True)
    (folder / "fab" / "rev_A").mkdir(parents=True)
    shutil.copyfile(folder / f"{name}-gerber.zip", folder / "fab" / "rev_A" / f"{name}-gerber.zip")
    (folder / "ZAPUSK.md").write_text(
        "# Запуск blinky555\n\n| Шаг | Итог |\n| --- | --- |\n| Осмотр | ок |\n| Сопротивление питания | 12 кОм |\n"
        "| Питание с ограничением 50 мА | 9 мА |\n| Напряжения | 9.0 В |\n| Функция: частота мигания | 1.1 Гц |\n",
        encoding="utf-8")
    (folder / "CHANGELOG.md").write_text("# CHANGELOG\n\n## rev B\n- R3 330 Ом\n\n## rev A\n- первый заказ\n",
                                         encoding="utf-8")
    jobs = [{"id": str(uuid.uuid4()), "type": t, "settings": {}, "description": ""}
            for t in ("pcb_drc", "pcb_export_gerbers", "pcb_export_drill", "special_execute")]
    (folder / "release.kicad_jobset").write_text(json.dumps(
        {"jobs": jobs, "meta": {"version": 1},
         "outputs": [{"type": "archive", "settings": {"output_path": "release.zip"}, "only": []}]}, indent=2),
        encoding="utf-8")
    tdir = os.environ.get("KICAD_USER_TEMPLATE_DIR")
    if tdir:
        t = Path(tdir) / "zavod-2sloya"
        (t / "meta").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pro_f, t / "zavod-2sloya.kicad_pro")
        (t / "meta" / "info.html").write_text("<html><body>Правила завода, 2 слоя</body></html>", encoding="utf-8")
        (t / ".gitignore").write_text("*-backups/\nfp-info-cache\n", encoding="utf-8")
        shutil.copyfile(folder / "ZAPUSK.md", t / "ZAPUSK.md")
    return pcb


def stm32_l26(folder, variant="ok"):
    """stm32min после уроков 26 и 36: поля MPN и Voltage, перечни, варианты, защита USB у разъёма."""
    folder = F._fresh(folder)
    name = "stm32min"
    mpn = {"U1": "STM32G431KBT6", "C1": "CL21B104KBCNNNC", "C2": "CL21B104KBCNNNC", "C3": "CL21B104KBCNNNC",
           "C4": "CL21A106KAYNNNE", "C5": "CL21B105KBFNNNE", "C6": "CL21B104KBCNNNC", "R1": "RC0805FR-0710KL",
           "R2": "RC0805FR-071KL", "D1": "LTST-C171GKT", "J1": "PH-1x05", "J2": "PH-1x02", "J3": "PH-1x02",
           "U2": "USBLC6-2SC6"}
    parts = [dict(p) for p in F.STM_PARTS] + [
        F._P("U2", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", (203.2, 165.1))]
    for p in parts:
        if p["ref"] in mpn:
            p["props"] = {"MPN": mpn[p["ref"]]}
            if p["ref"].startswith("C"):
                p["props"]["Voltage"] = "16V"
    conns = dict(F.STM_CONNS, **{"U2.1": "/USB_D+", "U2.6": "/USB_D+", "U2.3": "/USB_D-", "U2.4": "/USB_D-",
                                 "U2.2": "GND", "U2.5": "+3V3"})
    su = F.make_sch(folder / f"{name}.kicad_sch", name, parts, conns, title=name, flags=("+3V3", "GND"))
    F.make_pro(folder, name)
    place = {"U1": (115, 112, 0, "F"), "C4": (104, 118, 0, "F"), "C5": (108, 122, 0, "F"), "C6": (104, 106, 0, "F"),
             "R1": (104, 109, 0, "F"), "R2": (124, 104, 0, "F"), "D1": (127, 104, 0, "F"), "J1": (127, 113, 0, "F"),
             "J2": (102.5, 112, 0, "F"), "J3": (103, 123, 90, "F"), "U2": (108, 125.5, 0, "F"),
             **{f"TP{1 + i}": (113 + 3 * i, 104, 0, "F") for i in range(3)},
             "C1": (104, 102.5, 0, "F"), "C2": (122, 120, 0, "F"), "C3": (115, 120, 0, "F")}
    F.make_pcb(folder / f"{name}.kicad_pcb", parts, conns, su, (100, 100, 130, 127), place)
    s = str(folder / f"{name}.kicad_sch")
    common = ["--fields", "Reference,Value,Footprint,MPN,${QUANTITY}", "--labels", "Refs,Value,Footprint,MPN,Qty",
              "--group-by", "Value,Footprint,MPN"]
    subprocess.run([KCLI, "sch", "export", "bom", *common, "-o", str(folder / "bom.csv"), s], check=True, capture_output=True)
    shutil.copyfile(folder / "bom.csv", folder / "bom_full.csv")
    rows = (folder / "bom.csv").read_text(encoding="utf-8").splitlines()
    (folder / "bom_no_usb.csv").write_text("\n".join(r for r in rows if "J3" not in r and "U2" not in r) + "\n",
                                           encoding="utf-8")
    return folder / f"{name}.kicad_pcb"


def _sheet(name, file, at, sid, project, root, page):
    x, y = at
    eff = ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "bottom"]]
    return ["sheet", ["at", f"{x:g}", f"{y:g}"], ["size", "25.4", "12.7"], ["exclude_from_sim", "no"],
            ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"], ["fields_autoplaced", "yes"],
            ["stroke", ["width", "0.1524"], ["type", "solid"]], ["fill", ["color", "0", "0", "0", "0.0000"]],
            ["uuid", Q(sid)],
            ["property", Q("Sheetname"), Q(name), ["at", f"{x:g}", f"{y - 0.7:g}", "0"], eff],
            ["property", Q("Sheetfile"), Q(file), ["at", f"{x:g}", f"{y + 13.3:g}", "0"],
             ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "top"]]],
            ["instances", ["project", Q(project), ["path", Q("/" + root), ["page", Q(str(page))]]]]]


def stm32_l22(folder, variant="ok"):
    """stm32min после урока 22: листы POWER, MCU, USB; лист светодиода трижды; шина PA[0..7]."""
    folder = F._fresh(folder)
    name = "stm32min"
    root = str(uuid.uuid4())
    sid = {k: str(uuid.uuid4()) for k in ("POWER", "MCU", "USB", "LED1", "LED2", "LED3")}
    P = {p["ref"]: p for p in F.STM_PARTS}
    groups = {"power": ["J2", "C4", "C5"], "mcu": ["U1", "C1", "C2", "C3", "C6", "R1", "J1"], "usb": ["J3"]}
    for file, refs in groups.items():
        parts = [dict(P[r]) for r in refs]
        conns = {k: v for k, v in F.STM_CONNS.items() if k.split(".")[0] in refs}
        extra = []
        if file == "mcu":
            parts.append(F._P("J4", "Connector_Generic:Conn_01x08", "PORT",
                              "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical", (241.3, 152.4)))
            for i in range(8):
                conns[f"U1.{5 + i}"] = f"/PA{i}"
                conns[f"J4.{1 + i}"] = f"/PA{i}"
            conns.pop("U1.10", None)
            conns["U1.10"] = "/PA5"
            extra = [F.sch_text("PA[0..7]", (228.6, 140))]
        sname = file.upper()
        F.make_sch(folder / f"{file}.kicad_sch", name, parts, conns, title=sname, flags=("+3V3", "GND"), extra=extra,
                   insts=[(f"/{root}/{sid[sname]}", "")])
    led = [F._P("R5", "Device:R", "1k", F.R0805, (101.6, 76.2)),
           F._P("D5", "Device:LED", "green", "LED_SMD:LED_0805_2012Metric", (127, 76.2))]
    F.make_sch(folder / "led.kicad_sch", name, led, {"R5.1": "+3V3", "R5.2": "/A", "D5.2": "/A", "D5.1": "GND"},
               title="LED", flags=(), insts=[(f"/{root}/{sid[f'LED{i}']}", str(i)) for i in (1, 2, 3)])
    files = [("POWER", "power.kicad_sch"), ("MCU", "mcu.kicad_sch"), ("USB", "usb.kicad_sch")]
    if variant == "ok":
        files += [(f"LED{i}", "led.kicad_sch") for i in (1, 2, 3)]
    sheets = [_sheet(n, f, (50.8 + 40.64 * (k % 3), 50.8 + 30.48 * (k // 3)), sid[n], name, root, k + 2)
              for k, (n, f) in enumerate(files)]
    doc = ["kicad_sch", ["version", "20260101"], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
           ["uuid", Q(root)], ["paper", Q("A4")], ["lib_symbols"]] + sheets + \
          [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]], ["embedded_fonts", "no"]]
    (folder / f"{name}.kicad_sch").write_text(sexpr.dumps(doc) + "\n", encoding="utf-8")
    F.make_pro(folder, name)
    return folder / f"{name}.kicad_pcb"


PCM_PINS = [("3", "VCC", "power_in", (0, 10.16, 270)), ("4", "VDD", "power_in", (2.54, 10.16, 270)),
            ("2", "AGND", "power_in", (0, -10.16, 90)), ("5", "DGND", "power_in", (2.54, -10.16, 90)),
            ("13", "VINL", "input", (-10.16, 5.08, 0)), ("14", "VINR", "input", (-10.16, 2.54, 0)),
            ("6", "SCKI", "input", (-10.16, 0, 0)), ("10", "MD0", "input", (-10.16, -2.54, 0)),
            ("11", "MD1", "input", (-10.16, -5.08, 0)), ("12", "FMT", "input", (-10.16, -7.62, 0)),
            ("1", "VREF", "passive", (-10.16, 7.62, 0)), ("9", "DOUT", "output", (10.16, 0, 180)),
            ("7", "LRCK", "bidirectional", (10.16, 2.54, 180)), ("8", "BCK", "bidirectional", (10.16, 5.08, 180))]


def _sprop(k, v, hide=False):
    p = ["property", Q(k), Q(v), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]]
    if hide:
        p[-1].append(["hide", "yes"])
    return p


def _pcm_symbol(bad):
    pins = []
    for num, nm, typ, (x, y, a) in PCM_PINS:
        if bad and num == "1":
            typ = "input"
        pins.append(["pin", typ, "line", ["at", f"{x:g}", f"{y:g}", str(a)], ["length", "2.54"],
                     ["name", Q(nm), ["effects", ["font", ["size", "1.27", "1.27"]]]],
                     ["number", Q(num), ["effects", ["font", ["size", "1.27", "1.27"]]]]])
    return ["symbol", Q("PCM1808"), ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
            _sprop("Reference", "U"), _sprop("Value", "PCM1808"),
            _sprop("Footprint", "my_footprints:TI_PW-14_PCM1808", True),
            _sprop("Datasheet", "https://www.ti.com/lit/ds/symlink/pcm1808.pdf", True),
            _sprop("Description", "Audio ADC 24 bit", True),
            ["symbol", Q("PCM1808_0_1"), ["rectangle", ["start", "-7.62", "7.62"], ["end", "7.62", "-7.62"],
                                         ["stroke", ["width", "0.254"], ["type", "default"]], ["fill", ["type", "background"]]]],
            ["symbol", Q("PCM1808_1_1")] + pins, ["embedded_fonts", "no"]]


def _pcm_fp(bad):
    h, w, row = (0.45, 1.5, 5.8) if not bad else (0.5, 1.5, 5.6)
    stroke = lambda wd: ["stroke", ["width", str(wd)], ["type", "solid"]]  # noqa: E731
    node = ["footprint", Q("TI_PW-14_PCM1808"), ["version", "20241229"], ["generator", Q("pcbnew")],
            ["generator_version", Q("10.0")], ["layer", Q("F.Cu")],
            ["property", Q("Reference"), Q("REF**"), ["at", "0", "-3.8", "0"], ["layer", Q("F.SilkS")],
             ["effects", ["font", ["size", "1", "1"], ["thickness", "0.15"]]]],
            ["property", Q("Value"), Q("TI_PW-14_PCM1808"), ["at", "0", "3.8", "0"], ["layer", Q("F.Fab")],
             ["effects", ["font", ["size", "1", "1"], ["thickness", "0.15"]]]],
            ["attr", "smd"]]
    for (a, b) in (((-3.9, -2.75), (3.9, -2.75)), ((3.9, -2.75), (3.9, 2.75)), ((3.9, 2.75), (-3.9, 2.75)),
                   ((-3.9, 2.75), (-3.9, -2.75))):
        node.append(["fp_line", ["start", f"{a[0]:g}", f"{a[1]:g}"], ["end", f"{b[0]:g}", f"{b[1]:g}"], stroke(0.05),
                     ["layer", Q("F.CrtYd")]])
    node.append(["fp_circle", ["center", "-1.6", "-2"], ["end", "-1.4", "-2"], stroke(0.1), ["fill", "no"],
                 ["layer", Q("F.Fab")]])
    node.append(["fp_line", ["start", "-2.2", "-2.6"], ["end", "-3.65", "-2.6"], stroke(0.12), ["layer", Q("F.SilkS")]])
    for i in range(14):
        n = i + 1
        x = -row / 2 if n <= 7 else row / 2
        y = -1.95 + 0.65 * i if n <= 7 else 1.95 - 0.65 * (i - 7)
        node.append(["pad", Q(str(n)), "smd", "roundrect", ["at", f"{x:g}", f"{y:g}"], ["size", f"{w:g}", f"{h:g}"],
                     ["layers", Q("F.Cu"), Q("F.Mask"), Q("F.Paste")], ["roundrect_rratio", "0.25"]])
    if not bad:
        node.append(["model", Q("${KICAD10_3DMODEL_DIR}/Package_SO.3dshapes/TSSOP-14_4.4x5mm_P0.65mm.step"),
                     ["offset", ["xyz", "0", "0", "0"]], ["scale", ["xyz", "1", "1", "1"]],
                     ["rotate", ["xyz", "0", "0", "0"]]])
    node.append(["embedded_fonts", "no"])
    return node


def pcm1808(folder, variant="ok"):
    """Уроки 23–24: свой символ PCM1808 (+ производный и составной), своё посадочное место, привязка, плата."""
    folder = F._fresh(folder)
    name = "pcm1808"
    bad = variant == "bad"
    syms = [_pcm_symbol(bad)]
    if not bad:
        syms.append(["symbol", Q("PCM1808-Q1"), ["extends", Q("PCM1808")], _sprop("Reference", "U"),
                     _sprop("Value", "PCM1808-Q1"), _sprop("Footprint", "my_footprints:TI_PW-14_PCM1808", True),
                     _sprop("Datasheet", "https://www.ti.com/lit/ds/symlink/pcm1808-q1.pdf", True),
                     ["embedded_fonts", "no"]])
        op = sexpr.load(F.share_dir() / "symbols" / "Amplifier_Operational.kicad_sym")
        tlv = next(s for s in sexpr.kids(op, "symbol") if s[1] == "TLV9062xD")
        if sexpr.val(tlv, "extends"):
            tlv = next(s for s in sexpr.kids(op, "symbol") if s[1] == sexpr.val(tlv, "extends"))
        dual = copy.deepcopy(tlv)
        old = dual[1]
        dual[1] = Q("DUALOP")
        for x in dual:
            if isinstance(x, list) and x and x[0] == "symbol":
                x[1] = Q(str(x[1]).replace(old, "DUALOP", 1))
        syms.append(dual)
    lib = ["kicad_symbol_lib", ["version", "20241209"], ["generator", Q("kicad_symbol_editor")],
           ["generator_version", Q("10.0")]] + syms
    (folder / "my_symbols.kicad_sym").write_text(sexpr.dumps(lib) + "\n", encoding="utf-8")
    (folder / "sym-lib-table").write_text('(sym_lib_table\n  (version 7)\n  (lib (name "my_symbols")(type "KiCad")'
                                          '(uri "${KIPRJMOD}/my_symbols.kicad_sym")(options "")(descr ""))\n)\n',
                                          encoding="utf-8")
    (folder / "my_footprints.pretty").mkdir()
    (folder / "my_footprints.pretty" / "TI_PW-14_PCM1808.kicad_mod").write_text(sexpr.dumps(_pcm_fp(bad)) + "\n",
                                                                                 encoding="utf-8")
    (folder / "fp-lib-table").write_text('(fp_lib_table\n  (version 7)\n  (lib (name "my_footprints")(type "KiCad")'
                                         '(uri "${KIPRJMOD}/my_footprints.pretty")(options "")(descr ""))\n)\n',
                                         encoding="utf-8")
    F.PROJECT_LIBS["my_symbols"] = folder / "my_symbols.kicad_sym"
    F._LIBS.pop("my_symbols", None)
    parts = [F._P("U1", "my_symbols:PCM1808", "PCM1808", "my_footprints:TI_PW-14_PCM1808", (127, 101.6))]
    conns = {"U1.3": "+5V", "U1.4": "+3V3", "U1.2": "GND", "U1.5": "GND"}
    su = F.make_sch(folder / f"{name}.kicad_sch", name, parts, conns, title=name, flags=("+5V", "+3V3", "GND"))
    F.make_pro(folder, name)
    F.make_pcb(folder / f"{name}.kicad_pcb", parts, conns, su, (100, 100, 130, 120), {"U1": (115, 110, 0, "F")})
    return folder / f"{name}.kicad_pcb"


def rcfilter(folder, variant="ok"):
    """Урок 25 А: R 1 кОм, C 159 нФ, источник синуса, директива .ac. Платы нет."""
    folder = F._fresh(folder)
    name = "rcfilter"
    parts = [F._P("R1", "Device:R", "1k", F.R0805, (101.6, 76.2)),
             F._P("C1", "Device:C", "159n" if variant == "ok" else "100n", F.C0805, (127, 88.9)),
             F._P("V1", "Simulation_SPICE:VSIN", "VSIN", "", (76.2, 88.9))]
    conns = {"V1.1": "/IN", "V1.2": "GND", "R1.1": "/IN", "R1.2": "/OUT", "C1.1": "/OUT", "C1.2": "GND"}
    extra = [F.sch_text(".ac dec 10 10 100k", (76.2, 120))] if variant == "ok" else []
    F.make_sch(folder / f"{name}.kicad_sch", name, parts, conns, title=name, flags=("GND",), extra=extra)
    F.make_pro(folder, name)
    return folder / f"{name}.kicad_pcb"


def multichannel(folder, variant="ok"):
    """Урок 27: копия multichannel; ok — каналы размножены и разведены (как в готовом демо)."""
    from praktikum.paths import demos_dir
    folder = Path(folder)
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(demos_dir() / "multichannel", folder)
    if variant == "ok":
        shutil.copyfile(folder / "multichannel_mixer.kicad_pcb", folder / "multichannel_mixer-unrouted.kicad_pcb")
    return folder / "multichannel_mixer-unrouted.kicad_pcb"


BUILDERS4 = {"blinky555-l4": blinky_l4, "stm32min-l26": stm32_l26, "stm32min-l22": stm32_l22, "pcm1808": pcm1808,
             "rcfilter": rcfilter, "multichannel": multichannel}
