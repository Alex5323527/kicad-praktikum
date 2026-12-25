"""Эталонные проекты уроков для самопроверки автопроверки (запускать Python из KiCad 10).

Строит в указанной папке проект так, как его сделал бы ученик по уроку:
схему (из штатных символов KiCad, соединения — символами питания и метками на концах
выводов), плату (pcbnew: посадочные места, контур, дорожки, полигон), файлы Gerber.

  python tests/lesson_fixtures.py urok-0-4 <папка>
  python tests/lesson_fixtures.py blinky555 <папка>
"""
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from praktikum import sexpr  # noqa: E402
from praktikum.paths import kicad_cli, share_dir  # noqa: E402
from praktikum.sexpr import Q  # noqa: E402

POWER = {"VCC", "GND", "+9V", "VBUS", "+3V3", "+12V", "+5V"}


def uid():
    return Q(str(uuid.uuid4()))


# --- символы ---------------------------------------------------------------------

_LIBS = {}


def lib_symbol(lib_id):
    """Символ из штатной библиотеки, развёрнутый (extends → полное описание), имя lib:name."""
    lib, nm = lib_id.split(":")
    if lib not in _LIBS:
        _LIBS[lib] = sexpr.load(PROJECT_LIBS.get(lib) or share_dir() / "symbols" / f"{lib}.kicad_sym")
    syms = {s[1]: s for s in sexpr.kids(_LIBS[lib], "symbol")}
    s = syms[nm]
    parent = sexpr.val(s, "extends")
    if parent:
        base = syms[parent]
        props = {p[1]: p for p in sexpr.kids(s, "property")}
        body = []
        for x in base[2:]:
            if isinstance(x, list) and x[0] == "property" and x[1] in props:
                body.append(props.pop(x[1]))
            elif isinstance(x, list) and x[0] == "symbol":
                body.append([x[0], Q(str(x[1]).replace(parent, nm, 1))] + x[2:])
            else:
                body.append(x)
        body = list(props.values()) + body
        s = ["symbol", Q(nm)] + body
    return ["symbol", Q(lib_id)] + s[2:]


def pins(sym, unit=1):
    """{номер: (x, y)} — концы выводов в координатах символа (единица 1)."""
    out = {}
    for sub in sexpr.kids(sym, "symbol"):
        parts = str(sub[1]).rsplit("_", 2)
        if len(parts) == 3 and parts[1] not in ("0", str(unit)):
            continue
        for p in sexpr.kids(sub, "pin"):
            x, y, _ = sexpr.xy(p)
            out[str(sexpr.val(p, "number"))] = (x, y)
    return out


def _prop(name, value, at, hide=False):
    p = ["property", Q(name), Q(value), ["at", f"{at[0]:g}", f"{at[1]:g}", "0"]]
    if hide:
        p.append(["hide", "yes"])
    p.append(["effects", ["font", ["size", "1.27", "1.27"]]])
    return p


PROJECT_LIBS = {}  # {библиотека: путь .kicad_sym} — проектные библиотеки ученика


def sch_symbol(lib_id, ref, value, fp, at, root, project, sym_uuid, unit=1, props=None, insts=None):
    """insts: [(путь экземпляра, обозначение)] — для листа, вставленного несколько раз."""
    x, y = at
    ls = lib_symbol(lib_id)
    node = ["symbol", ["lib_id", Q(lib_id)], ["at", f"{x:g}", f"{y:g}", "0"], ["unit", str(unit)],
            ["exclude_from_sim", "no"], ["in_bom", str(sexpr.val(ls, "in_bom", "yes"))],
            ["on_board", str(sexpr.val(ls, "on_board", "yes"))], ["dnp", "no"],
            ["uuid", Q(sym_uuid)],
            _prop("Reference", ref, (x + 2, y - 3)), _prop("Value", value, (x + 2, y + 3)),
            _prop("Footprint", fp, (x, y), hide=True), _prop("Datasheet", "", (x, y), hide=True)]
    for k, v in (props or {}).items():
        node.append(_prop(k, v, (x, y), hide=True))
    for n in pins(lib_symbol(lib_id), unit):
        node.append(["pin", Q(n), ["uuid", uid()]])
    node.append(["instances", ["project", Q(project)] +
                 [["path", Q(pth), ["reference", Q(r)], ["unit", str(unit)]]
                  for pth, r in (insts or [("/" + root, ref)])]])
    return node


def make_sch(path, project, parts, conns, title="", flags=("VCC", "GND"), extra=(), insts=None, tb=None):
    """parts: [{ref, lib, value, fp, at, props}]; conns: {"R1.1": "VCC"}. Возвращает {ref: uuid символа}.
    extra — узлы, дописываемые в схему (тексты, листы); insts — [(путь экземпляра, суффикс обозначения)]
    для листа, который вставлен несколько раз; tb — поля основной надписи."""
    root = str(uuid.uuid4())
    used = {}
    body = []
    uuids = {}
    npwr = 0

    def inst_of(ref):
        return [(pth, ref + sfx) for pth, sfx in insts] if insts else None
    for p in parts:
        used[p["lib"]] = lib_symbol(p["lib"])
        su = str(uuid.uuid4())
        uuids.setdefault(p["ref"], su)  # у многоэлементного символа посадочное место привязано к первому элементу
        body.append(sch_symbol(p["lib"], p["ref"], p["value"], p.get("fp", ""), p["at"], root, project, su,
                               p.get("unit", 1), p.get("props"), inst_of(p["ref"])))
    flagged = set()
    for pin, net in conns.items():
        ref, num = pin.split(".")
        part = next(p for p in parts if p["ref"] == ref and num in pins(used[p["lib"]], p.get("unit", 1)))
        px, py = pins(used[part["lib"]], part.get("unit", 1))[num]
        x, y = part["at"][0] + px, part["at"][1] - py
        if net in POWER:
            for lib_id, val in ([("power:" + net, net)] +
                                ([("power:PWR_FLAG", "PWR_FLAG")] if net in flags and net not in flagged else [])):
                used[lib_id] = lib_symbol(lib_id)
                npwr += 1
                pref = f"#PWR{npwr:02d}" if "FLAG" not in lib_id else f"#FLG{npwr:02d}"
                body.append(sch_symbol(lib_id, pref, val, "", (x, y), root, project, str(uuid.uuid4()),
                                       insts=inst_of(pref)))
            flagged.add(net)
        else:
            body.append(["label", Q(net.lstrip("/")), ["at", f"{x:g}", f"{y:g}", "0"],
                         ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "bottom"]],
                         ["uuid", uid()]])
    doc = ["kicad_sch", ["version", "20260101"], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
           ["uuid", Q(root)], ["paper", Q("A4")],
           ["title_block", ["title", Q(title)], ["date", Q("2026-11-29")]] +
           [[k, Q(v)] if k != "comment" else ["comment", str(v[0]), Q(v[1])] for k, v in (tb or [])],
           ["lib_symbols"] + list(used.values())] + body + list(extra) + \
          ([["sheet_instances", ["path", Q("/"), ["page", Q("1")]]]] if not insts else []) + [["embedded_fonts", "no"]]
    Path(path).write_text(sexpr.dumps(doc) + "\n", encoding="utf-8")
    make_sch.root = root
    return uuids


def sch_text(text, at):
    return ["text", Q(text), ["exclude_from_sim", "no"], ["at", f"{at[0]:g}", f"{at[1]:g}", "0"],
            ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "bottom"]], ["uuid", uid()]]


# --- проект ----------------------------------------------------------------------

def make_pro(folder, name, default_track=0.25, classes=None, patterns=None, extra_ds=None):
    pro = json.loads((share_dir() / "template" / "kicad.kicad_pro").read_text(encoding="utf-8"))
    pro["meta"]["filename"] = name + ".kicad_pro"
    ns = pro.setdefault("net_settings", {})
    cls = ns.get("classes") or [{"name": "Default"}]
    cls[0]["track_width"] = default_track
    for c in classes or []:
        cls.append(dict(cls[0], **c))
    ns["classes"] = cls
    ns["netclass_patterns"] = [{"netclass": c, "pattern": p} for p, c in (patterns or {}).items()]
    if extra_ds:
        ds = pro.setdefault("board", {}).setdefault("design_settings", {})
        for k, v in extra_ds.items():
            if isinstance(v, dict):
                ds.setdefault(k, {}).update(v)
            else:
                ds[k] = v
    (Path(folder) / f"{name}.kicad_pro").write_text(json.dumps(pro, indent=2), encoding="utf-8")


# --- плата -----------------------------------------------------------------------

def make_pcb(path, parts, conns, sym_uuids, outline, place, tracks=(), vias=(), zones=(), texts=(), refs=None,
             layers=2, lines=(), stackup=None):
    """place: {ref: (x, y, угол, сторона 'F'|'B')}; tracks: [(net, слой, ширина, [(x,y), ...])].
    lines: [(слой, (x1, y1), (x2, y2))] — графика; stackup: [(имя, тип, толщина)] — стек в файл."""
    import pcbnew
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(layers)
    nets = {}
    for n in sorted(set(conns.values())):
        ni = pcbnew.NETINFO_ITEM(board, n)
        board.Add(ni)
        nets[n] = ni
    fpdir = share_dir() / "footprints"
    mm = pcbnew.FromMM
    for p in parts:
        if not p.get("fp") or p.get("unit", 1) != 1:
            continue
        lib, nm = p["fp"].split(":")
        own = Path(path).parent / f"{lib}.pretty"  # проектная библиотека посадочных мест
        fp = pcbnew.FootprintLoad(str(own if own.is_dir() else fpdir / f"{lib}.pretty"), nm)
        fp.SetFPIDAsString(p["fp"])
        fp.SetReference(p["ref"])
        fp.SetValue(p["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + sym_uuids[p["ref"]]))
        board.Add(fp)
        x, y, ang, side = place[p["ref"]]
        fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        if ang:
            fp.SetOrientationDegrees(ang)
        if side == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        if refs and p["ref"] in refs:  # None — спрятать обозначение, (x, y) — поставить
            pos = refs[p["ref"]]
            if pos is None:
                fp.Reference().SetVisible(False)
            else:
                fp.Reference().SetPosition(pcbnew.VECTOR2I(mm(pos[0]), mm(pos[1])))
        for pad in fp.Pads():
            net = conns.get(f"{p['ref']}.{pad.GetNumber()}")
            if net:
                pad.SetNet(nets[net])
    x0, y0, x1, y1 = outline
    r = pcbnew.PCB_SHAPE(board)
    r.SetShape(pcbnew.SHAPE_T_RECTANGLE)
    r.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0)))
    r.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    r.SetLayer(pcbnew.Edge_Cuts)
    r.SetWidth(mm(0.1))
    board.Add(r)
    for net, layer, w, pts in tracks:
        for a, b in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1])))
            t.SetEnd(pcbnew.VECTOR2I(mm(b[0]), mm(b[1])))
            t.SetWidth(mm(w))
            t.SetLayer(board.GetLayerID(layer))
            t.SetNet(nets[net])
            board.Add(t)
    for net, (x, y) in vias:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        v.SetFrontWidth(mm(0.8))
        v.SetDrill(mm(0.4))
        v.SetNet(nets[net])
        board.Add(v)
    for net, layer, (zx0, zy0, zx1, zy1) in zones:
        z = pcbnew.ZONE(board)
        z.SetLayer(board.GetLayerID(layer))
        z.SetNet(nets[net])
        ol = z.Outline()
        ol.NewOutline()
        for (px, py) in ((zx0, zy0), (zx1, zy0), (zx1, zy1), (zx0, zy1)):
            ol.Append(mm(px), mm(py))
        board.Add(z)
    for text, layer, (x, y), h in texts:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetLayer(board.GetLayerID(layer))
        t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h)))
        t.SetTextThickness(mm(h * 0.15))
        board.Add(t)
    for layer, a, b in lines:
        g = pcbnew.PCB_SHAPE(board)
        g.SetShape(pcbnew.SHAPE_T_SEGMENT)
        g.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1])))
        g.SetEnd(pcbnew.VECTOR2I(mm(b[0]), mm(b[1])))
        g.SetLayer(board.GetLayerID(layer))
        g.SetWidth(mm(0.15))
        board.Add(g)
    if zones:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(path), board)
    if stackup:  # стек через SWIG не задать: дописываем блок так, как его пишет KiCad
        root = sexpr.load(path)
        setup = sexpr.kid(root, "setup")
        st = ["stackup"]
        for nm, typ, th in stackup:
            node = ["layer", Q(nm), ["type", Q(typ)]]
            if th is not None:
                node.append(["thickness", f"{th:g}"])
            if typ in ("core", "prepreg"):
                node += [["material", Q("FR4")], ["epsilon_r", "4.5"], ["loss_tangent", "0.02"]]
            st.append(node)
        st += [["copper_finish", Q("None")], ["dielectric_constraints", "no"]]
        setup.insert(1, st)
        Path(path).write_text(sexpr.dumps(root) + "\n", encoding="utf-8")


def plot_gerbers(pcb, outdir):
    outdir.mkdir(exist_ok=True)
    cli = str(kicad_cli())
    layers = "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
    subprocess.run([cli, "pcb", "export", "gerbers", "--layers", layers, "-o", str(outdir) + "/", str(pcb)],
                   check=True, capture_output=True)
    subprocess.run([cli, "pcb", "export", "drill", "--excellon-separate-th", "--generate-map", "--map-format",
                    "gerberx2", "-o", str(outdir) + "/", str(pcb)], check=True, capture_output=True)


# --- урок 0.4 --------------------------------------------------------------------

U04_PARTS = [
    {"ref": "BT1", "lib": "Device:Battery_Cell", "value": "3V", "at": (60.96, 81.28),
     "fp": "Battery:BatteryHolder_Keystone_1058_1x2032"},
    {"ref": "R1", "lib": "Device:R", "value": "1k", "at": (91.44, 71.12),
     "fp": "Resistor_THT:R_Axial_DIN0309_L9.0mm_D3.2mm_P12.70mm_Horizontal"},
    {"ref": "D1", "lib": "Device:LED", "value": "red", "at": (121.92, 81.28), "fp": "LED_THT:LED_D5.0mm"},
]
U04_CONNS = {"BT1.1": "VCC", "BT1.2": "GND", "R1.1": "VCC", "R1.2": "/led", "D1.2": "/led", "D1.1": "GND"}


def urok_0_4(folder, variant="ok"):
    """Урок 0.4. variant: ok | thin | nozone | open | b (задание В выполнено)."""
    folder = Path(folder)
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    name = "urok-0-4"
    parts = [dict(p) for p in U04_PARTS]
    conns = dict(U04_CONNS)
    if variant == "b":
        parts[1]["value"] = "470"
        parts += [{"ref": "H1", "lib": "Mechanical:MountingHole", "value": "MountingHole", "at": (60.96, 121.92),
                   "fp": "MountingHole:MountingHole_3.2mm_M3"},
                  {"ref": "H2", "lib": "Mechanical:MountingHole", "value": "MountingHole", "at": (81.28, 121.92),
                   "fp": "MountingHole:MountingHole_3.2mm_M3"}]
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, conns, title="Первая плата")
    make_pro(folder, name, default_track=0.4)
    place = {"BT1": (120, 121.5, 0, "B"), "R1": (106, 105, 0, "F"), "D1": (128, 105, 180, "F")}
    if variant == "b":
        place.update({"H1": (104, 130, 0, "F"), "H2": (136, 130, 0, "F")})
    w = 0.25 if variant == "thin" else 0.4
    tracks = [("/led", "F.Cu", w, [(118.7, 105), (125.46, 105)])]
    import pcbnew
    tmp = folder / "_probe.kicad_pcb"  # координаты площадок держателя после переворота
    make_pcb(tmp, parts, conns, su, (100, 100, 140, 135), place)
    b = pcbnew.LoadBoard(str(tmp))
    pads = {f"{f.GetReference()}.{p.GetNumber()}": (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
            for f in b.GetFootprints() for p in f.Pads()}
    tmp.unlink()
    plus = pads["BT1.1"]
    if variant != "open":
        tracks.append(("VCC", "B.Cu", w, [plus, (plus[0], 108), (106, 108), (106, 105)]))
    zones = [] if variant == "nozone" else [("GND", "B.Cu", (100.5, 100.5, 139.5, 134.5))]
    if variant == "nozone":  # без полигона минус и катод соединим дорожкой
        tracks.append(("GND", "B.Cu", w, [pads["BT1.2"], (pads["BT1.2"][0], 108), (128, 108), (128, 105)]))
    make_pcb(folder / f"{name}.kicad_pcb", parts, conns, su, (100, 100, 140, 135), place, tracks, (), zones)
    plot_gerbers(folder / f"{name}.kicad_pcb", folder / "gerber")
    return folder / f"{name}.kicad_pcb"


# --- проект 1: мигалка blinky555 (уроки 2–8) -------------------------------------------

def _g(v):  # на сетку схемы 1.27 мм
    return round(v / 1.27) * 1.27


B_PARTS = [
    {"ref": "U1", "lib": "Timer:NE555P", "value": "NE555P", "at": (_g(127), _g(90)), "fp": "Package_DIP:DIP-8_W7.62mm"},
    {"ref": "R1", "lib": "Device:R", "value": "1k", "at": (_g(80), _g(60)),
     "fp": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"},
    {"ref": "R2", "lib": "Device:R", "value": "15k", "at": (_g(95), _g(60)),
     "fp": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"},
    {"ref": "R3", "lib": "Device:R", "value": "470", "at": (_g(110), _g(60)),
     "fp": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"},
    {"ref": "C1", "lib": "Device:C_Polarized", "value": "47u", "at": (_g(80), _g(130)),
     "fp": "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"},
    {"ref": "C2", "lib": "Device:C", "value": "10n", "at": (_g(95), _g(130)),
     "fp": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"},
    {"ref": "C3", "lib": "Device:C", "value": "100n", "at": (_g(110), _g(130)),
     "fp": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"},
    {"ref": "D1", "lib": "Device:LED", "value": "red", "at": (_g(170), _g(60)), "fp": "LED_THT:LED_D5.0mm"},
    {"ref": "J1", "lib": "Connector_Generic:Conn_01x02", "value": "9V", "at": (_g(60), _g(95)),
     "fp": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"},
    {"ref": "H1", "lib": "Mechanical:MountingHole", "value": "M3", "at": (_g(60), _g(150)),
     "fp": "MountingHole:MountingHole_3.2mm_M3"},
    {"ref": "H2", "lib": "Mechanical:MountingHole", "value": "M3", "at": (_g(80), _g(150)),
     "fp": "MountingHole:MountingHole_3.2mm_M3"},
]
B_CONNS = {"U1.8": "+9V", "U1.4": "+9V", "U1.1": "GND", "U1.2": "/THR", "U1.6": "/THR", "U1.3": "/OUT",
           "U1.7": "/DIS", "U1.5": "/CV",
           "R1.1": "+9V", "R1.2": "/DIS", "R2.1": "/DIS", "R2.2": "/THR", "R3.1": "/LEDA", "R3.2": "/OUT",
           "C1.1": "/THR", "C1.2": "GND", "C2.1": "/CV", "C2.2": "GND", "C3.1": "+9V", "C3.2": "GND",
           "D1.2": "/LEDA", "D1.1": "GND", "J1.1": "+9V", "J1.2": "GND"}
B_PLACE = {"U1": (120, 112, 0, "F"), "R1": (132, 104.38, 270, "F"), "R2": (136, 114.54, 270, "F"),
           "R3": (106, 130, 0, "F"), "C1": (140, 124.7, 0, "F"), "C2": (127.62, 127, 180, "F"),
           "C3": (125, 108, 180, "F"), "D1": (103.46, 125, 0, "F"), "J1": (104, 115, 0, "F"),
           "H1": (104, 104, 0, "F"), "H2": (146, 131, 0, "F")}
P9, SIG = 0.8, 0.3
B_TRACKS = [
    ("+9V", "F.Cu", P9, [(127.62, 112), (127.62, 106)]),
    ("+9V", "F.Cu", P9, [(116, 106), (125, 106)]), ("+9V", "F.Cu", P9, [(125, 106), (127.62, 106)]),
    ("+9V", "F.Cu", P9, [(127.62, 106), (132, 106), (132, 104.38)]),
    ("+9V", "F.Cu", P9, [(125, 108), (125, 106)]),
    ("+9V", "F.Cu", P9, [(116, 106), (116, 115)]), ("+9V", "F.Cu", P9, [(116, 115), (116, 119.62), (120, 119.62)]),
    ("+9V", "F.Cu", P9, [(104, 115), (116, 115)]),
    ("/DIS", "F.Cu", SIG, [(127.62, 114.54), (132, 114.54)]), ("/DIS", "F.Cu", SIG, [(132, 114.54), (136, 114.54)]),
    ("/THR", "F.Cu", SIG, [(136, 124.7), (130, 124.7), (130, 117.08), (127.62, 117.08)]),
    ("/THR", "F.Cu", SIG, [(136, 124.7), (140, 124.7)]),
    ("/THR", "F.Cu", SIG, [(127.62, 117.08), (123.81, 117.08), (123.81, 114.54), (120, 114.54)]),
    ("/CV", "F.Cu", SIG, [(127.62, 119.62), (127.62, 127)]),
    ("/OUT", "B.Cu", SIG, [(120, 117.08), (118, 117.08), (118, 130), (116.16, 130)]),
    ("/LEDA", "F.Cu", SIG, [(106, 130), (106, 125)]),
]
B_RULES = {"rules": {"min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.45,
                     "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.3},
           "track_widths": [0.0, 0.3, 0.5, 0.8],
           "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3}]}


def blinky555(folder, variant="ok"):
    """Проект 1 по урокам 2–8. variant: ok | sch (только схема) | farcap | cut (земля разрезана)."""
    import zipfile
    folder = Path(folder)
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    name = "blinky555"
    parts = [dict(p) for p in B_PARTS]
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, B_CONNS, title="blinky555", flags=("+9V", "GND"))
    if variant == "sch":
        make_pro(folder, name)
        return folder / f"{name}.kicad_sch"
    place = dict(B_PLACE)
    tracks = list(B_TRACKS)
    if variant == "farcap":  # C3 отодвинут от выводов 8 и 1
        place["C3"] = (125, 104, 180, "F")
        tracks = [t for t in tracks if t[3][0] != (125, 108)] + [("+9V", "F.Cu", P9, [(125, 104), (125, 106)])]
    if variant == "cut":  # длинная дорожка снизу поперёк всей платы режет землю
        tracks.append(("/OUT", "B.Cu", SIG, [(116.16, 130), (116.16, 134.6)]))
        tracks.append(("/OUT", "B.Cu", SIG, [(118, 117.08), (118, 100.4)]))
    vias = ()
    if variant == "l9":  # урок 9 В: снизу только короткий нырок, дальше — по верху
        tracks = [t for t in tracks if t[0] != "/OUT"] + [
            ("/OUT", "B.Cu", SIG, [(120, 117.08), (118, 117.08), (118, 123)]),
            ("/OUT", "F.Cu", SIG, [(118, 123), (118, 130), (116.16, 130)])]
        vias = [("/OUT", (118, 123))]
    texts = [("blinky555 rev A 2026-11-29", "F.Silkscreen", (127, 132.6), 1.0)]
    make_pcb(folder / f"{name}.kicad_pcb", parts, B_CONNS, su, (100, 100, 150, 135), place, tracks, vias,
             [("GND", "B.Cu", (100.3, 100.3, 149.7, 134.7))], texts,
             refs={"H1": None, "H2": None, "C3": (122.5, 103.8), "U1": (123.81, 122.6)})
    make_pro(folder, name, default_track=SIG, classes=[{"name": "POWER", "track_width": P9}],
             patterns={"+9V": "POWER", "GND": "POWER"}, extra_ds=B_RULES)
    pro = json.loads((folder / f"{name}.kicad_pro").read_text(encoding="utf-8"))
    pro["net_settings"]["classes"][0]["clearance"] = 0.2
    (folder / f"{name}.kicad_pro").write_text(json.dumps(pro, indent=2), encoding="utf-8")
    plot_gerbers(folder / f"{name}.kicad_pcb", folder / "gerber")
    with zipfile.ZipFile(folder / f"{name}-gerber.zip", "w") as z:
        for f in (folder / "gerber").iterdir():
            if f.suffix in (".drl",) or (f.suffix.startswith(".g") and "drl_map" not in f.name and f.suffix != ".gbrjob"):
                z.write(f, f.name)
    if variant == "l20":  # урок 20: проверка одной командой и набор заданий
        (folder / "check.cmd").write_text(
            "@echo off\nset CLI=kicad-cli\n%CLI% sch erc --exit-code-violations blinky555.kicad_sch || exit /b 1\n"
            "%CLI% pcb drc --schematic-parity --refill-zones --exit-code-violations blinky555.kicad_pcb\n",
            encoding="utf-8")
        jobs = [{"id": str(uuid.uuid4()), "type": t, "settings": {}, "description": ""}
                for t in ("pcb_export_gerbers", "pcb_export_drill", "sch_export_bom", "sch_export_plot_pdf")]
        (folder / "release.kicad_jobset").write_text(json.dumps(
            {"jobs": jobs, "meta": {"version": 1},
             "outputs": [{"type": "folder", "settings": {"output_path": "release"}, "only": []}]}, indent=2),
            encoding="utf-8")
    return folder / f"{name}.kicad_pcb"


# --- часть 2: уроки 9–14, проекты 2–4 -------------------------------------------------------

def _fresh(folder):
    folder = Path(folder)
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return folder


def probe(parts, conns, su, outline, place):
    """Площадки после расстановки: {"U1.5": ((x, y), (w, h))} — чтобы ставить детали вплотную."""
    import pcbnew
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="praktikum_probe_")) / "p.kicad_pcb"
    make_pcb(tmp, parts, conns, su, outline, place)
    b = pcbnew.LoadBoard(str(tmp))
    out = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            out[f"{f.GetReference()}.{p.GetNumber()}"] = (
                (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)),
                (pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())))
    shutil.rmtree(tmp.parent, ignore_errors=True)
    return out


def _P(ref, lib, value, fp, at):
    return {"ref": ref, "lib": lib, "value": value, "fp": fp, "at": (_g(at[0]), _g(at[1]))}


C0805, R0805 = "Capacitor_SMD:C_0805_2012Metric", "Resistor_SMD:R_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
TP = "TestPoint:TestPoint_Pad_D1.5mm"
HDR2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"


def blinky555_smd(folder, variant="ok"):
    """Урок 11: мигалка на SMD, плата меньше, файлы координат и BOM."""
    folder = _fresh(folder)
    name = "blinky555-smd"
    smd = {"U1": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "D1": "LED_SMD:LED_0805_2012Metric"}
    parts = []
    for p in B_PARTS:
        q = dict(p)
        if q["ref"] in smd:
            q["fp"] = smd[q["ref"]]
        elif q["ref"][0] in "RC":
            q["fp"] = R0805 if q["ref"][0] == "R" else C0805
        parts.append(q)
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, B_CONNS, title=name, flags=("+9V", "GND"))
    make_pro(folder, name)
    place = {"U1": (116, 111, 0, "F"), "R1": (110, 104, 0, "F"), "R2": (114, 104, 0, "F"), "R3": (118, 104, 0, "F"),
             "C1": (122, 104, 0, "F"), "C2": (110, 118, 0, "F"), "C3": (114, 118, 0, "F"), "D1": (118, 118, 0, "F"),
             "J1": (126, 110, 0, "F"), "H1": (104, 104, 0, "F"), "H2": (128, 118, 0, "F")}
    pcb = folder / f"{name}.kicad_pcb"
    make_pcb(pcb, parts, B_CONNS, su, (100, 100, 132, 122), place)
    cli = str(kicad_cli())
    subprocess.run([cli, "pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
                    "-o", str(folder / f"{name}-pos.csv"), str(pcb)], check=True, capture_output=True)
    if variant == "ok":
        subprocess.run([cli, "sch", "export", "bom", "-o", str(folder / f"{name}-bom.csv"),
                        str(folder / f"{name}.kicad_sch")], check=True, capture_output=True)
    return pcb


def pic_copy(folder, variant="plain"):
    """Копия демо pic_programmer. l13 — с правилом урока 13."""
    from praktikum.paths import demos_dir
    folder = Path(folder)
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(demos_dir() / "pic_programmer", folder)
    if variant == "l13":
        (folder / "pic_programmer.kicad_dru").write_text(
            '(version 1)\n(rule "vcc_pic_min_0.5"\n  (constraint track_width (min 0.5mm))\n'
            "  (condition \"A.NetName == '/pic_sockets/VCC_PIC'\"))\n", encoding="utf-8")
    return folder / "pic_programmer.kicad_pcb"


USB_PARTS = [
    _P("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "USB_C", "Connector_USB:USB_C_Receptacle_GCT_USB4085", (50.8, 76.2)),
    _P("U1", "Regulator_Linear:AP2112K-3.3", "AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", (127, 63.5)),
    _P("C1", "Device:C", "10u", C0805, (101.6, 63.5)), _P("C2", "Device:C", "10u", C0805, (152.4, 63.5)),
    _P("R1", "Device:R", "5.1k", R0805, (88.9, 101.6)), _P("R2", "Device:R", "5.1k", R0805, (101.6, 101.6)),
    _P("R3", "Device:R", "1k", R0805, (165.1, 63.5)),
    _P("D1", "Device:LED", "green", "LED_SMD:LED_0805_2012Metric", (177.8, 76.2)),
    _P("J2", "Connector_Generic:Conn_01x02", "3V3", HDR2, (190.5, 63.5)),
]
USB_CONNS = {**{f"J1.{p}": "VBUS" for p in ("A4", "A9", "B4", "B9")},
             **{f"J1.{p}": "GND" for p in ("A1", "A12", "B1", "B12", "SH")},
             "J1.A5": "/CC1", "J1.B5": "/CC2", "J1.A6": "/D+", "J1.B6": "/D+", "J1.A7": "/D-", "J1.B7": "/D-",
             "U1.1": "VBUS", "U1.3": "VBUS", "U1.2": "GND", "U1.5": "+3V3",
             "C1.1": "VBUS", "C1.2": "GND", "C2.1": "+3V3", "C2.2": "GND",
             "R1.1": "/CC1", "R1.2": "GND", "R2.1": "/CC2", "R2.2": "GND",
             "R3.1": "+3V3", "R3.2": "/LED", "D1.2": "/LED", "D1.1": "GND", "J2.1": "+3V3", "J2.2": "GND"}


def usb3v3(folder, variant="ok"):
    """Проект 2. variant: ok | far (C1 далеко, 2 перехода, без надписи) | onecc (один резистор на оба CC)."""
    folder = _fresh(folder)
    name = "usb3v3"
    parts = [dict(p) for p in USB_PARTS]
    conns = dict(USB_CONNS)
    if variant == "onecc":
        parts = [p for p in parts if p["ref"] != "R2"]
        conns = {k: v for k, v in conns.items() if not k.startswith("R2.")}
        conns["J1.B5"] = "/CC1"
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, conns, title=name, flags=("VBUS", "GND"))
    make_pro(folder, name)
    outline = (100, 100, 128, 120)
    place = {"J1": (104.5, 110, 270, "F"), "U1": (115, 110, 0, "F"), "C1": (111.6, 109.05, 90, "F"),
             "C2": (118.4, 109.05, 90, "F"), "R1": (112, 103, 0, "F"), "R2": (112, 117, 0, "F"),
             "R3": (122, 104, 0, "F"), "D1": (122, 107.5, 0, "F"), "J2": (124, 113, 0, "F")}
    if variant == "far":
        place["C1"] = (107, 117, 0, "F")
    vias = [("GND", p) for p in ((113, 106.5), (117, 106.5), (113, 113.5), (117, 113.5))]
    if variant == "far":
        vias = vias[:2]
    texts = [] if variant == "far" else [("3V3 max 0.25 A", "F.Silkscreen", (114, 118.5), 1.0)]
    make_pcb(folder / f"{name}.kicad_pcb", parts, conns, su, outline, place, (), vias,
             [("GND", "B.Cu", (100.3, 100.3, 127.7, 119.7))], texts)
    return folder / f"{name}.kicad_pcb"


BUCK_PARTS = [
    _P("U1", "Regulator_Switching:LMR33620ADDA", "LMR33620ADDA",
       "Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias", (127, 76.2)),
    _P("C1", "Device:C", "10u", C1206, (88.9, 76.2)), _P("C2", "Device:C", "220n", C0805, (101.6, 76.2)),
    _P("C3", "Device:C", "1u", C0805, (114.3, 114.3)), _P("C4", "Device:C", "100n", C0805, (152.4, 50.8)),
    _P("L1", "Device:L", "10u", "Inductor_SMD:L_Bourns_SRP7028A_7.3x6.6mm", (165.1, 76.2)),
    *[_P(f"C{5 + i}", "Device:C", "22u", C1206, (177.8 + 12.7 * i, 101.6)) for i in range(4)],
    _P("R1", "Device:R", "100k", R0805, (152.4, 114.3)), _P("R2", "Device:R", "24.9k", R0805, (165.1, 127)),
    *[_P(f"TP{1 + i}", "Connector:TestPoint", "TP", TP, (50.8 + 12.7 * i, 152.4)) for i in range(4)],
    _P("J1", "Connector_Generic:Conn_01x02", "12V", HDR2, (63.5, 76.2)),
    _P("J2", "Connector_Generic:Conn_01x02", "5V", HDR2, (241.3, 76.2)),
]
BUCK_CONNS = {"U1.2": "+12V", "U1.3": "+12V", "U1.1": "GND", "U1.9": "GND", "U1.8": "/SW", "U1.7": "/BOOT",
              "U1.6": "/VCC", "U1.5": "/FB",
              "C1.1": "+12V", "C1.2": "GND", "C2.1": "+12V", "C2.2": "GND", "C3.1": "/VCC", "C3.2": "GND",
              "C4.1": "/BOOT", "C4.2": "/SW", "L1.1": "/SW", "L1.2": "+5V",
              **{f"C{5 + i}.1": "+5V" for i in range(4)}, **{f"C{5 + i}.2": "GND" for i in range(4)},
              "R1.1": "+5V", "R1.2": "/FB", "R2.1": "/FB", "R2.2": "GND",
              "TP1.1": "+12V", "TP2.1": "+5V", "TP3.1": "/SW", "TP4.1": "GND",
              "J1.1": "+12V", "J1.2": "GND", "J2.1": "+5V", "J2.2": "GND"}


def buck5v(folder, variant="ok"):
    """Проект 4. variant: ok | bad (входной конденсатор далеко, FB вдоль катушки, SW тонкая, нет класса POWER)."""
    folder = _fresh(folder)
    name = "buck5v"
    parts = [dict(p) for p in BUCK_PARTS]
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, BUCK_CONNS, title=name, flags=("+12V", "GND"))
    outline = (100, 100, 142, 126)
    place = {"U1": (114, 112, 0, "F"), "L1": (128, 106, 0, "F"), "C3": (110, 118, 0, "F"), "C4": (119, 104, 0, "F"),
             "R1": (124, 118, 0, "F"), "R2": (120, 117, 0, "F"), "J1": (102.5, 111, 0, "F"), "J2": (139.5, 118, 0, "F"),
             **{f"C{5 + i}": (136, 104 + 3 * i, 0, "F") for i in range(4)},
             **{f"TP{1 + i}": (106 + 5 * i, 123, 0, "F") for i in range(4)},
             "C1": (104, 104, 90, "F"), "C2": (110, 110, 90, "F")}
    pads = probe(parts, BUCK_CONNS, su, outline, place)
    (p1, s1), (p2, s2) = pads["U1.1"], pads["U1.2"]
    if variant == "ok":  # 220 нФ вплотную к выводам 2 (VIN) и 1 (GND), 10 мкФ рядом
        cx = p1[0] - s1[0] / 2 - 0.4 - 0.7
        place["C2"] = (cx, (p1[1] + p2[1]) / 2, 90, "F")
        place["C1"] = (cx - 3.2, (p1[1] + p2[1]) / 2, 90, "F")
    else:
        place["C2"] = (104, 118, 0, "F")
        place["C1"] = (104, 104, 90, "F")
    pads = probe(parts, BUCK_CONNS, su, outline, place)
    p5, p8 = pads["U1.5"][0], pads["U1.8"][0]
    r2 = pads["R2.1"][0]
    (l1, ls) = pads["L1.1"]
    w = 1.0 if variant == "ok" else 0.4
    tracks = [("/SW", "F.Cu", w, [p8, l1[:2]]), ("+5V", "F.Cu", 1.0, [pads["L1.2"][0], pads["C5.1"][0]]),
              ("+12V", "F.Cu", 1.0, [pads["J1.1"][0], pads["C1.1"][0]])]
    if variant == "ok":
        tracks.append(("/FB", "F.Cu", 0.25, [p5, (p5[0] + 2.0, p5[1]), (p5[0] + 2.0, r2[1]), r2]))
    else:  # FB уходит вверх и идёт вдоль катушки
        yb = l1[1] + ls[1] / 2 + 0.6
        tracks.append(("/FB", "F.Cu", 0.25, [p5, (p5[0] + 2.0, p5[1]), (p5[0] + 2.0, yb), (l1[0] + 3, yb)]))
    make_pcb(folder / f"{name}.kicad_pcb", parts, BUCK_CONNS, su, outline, place, tracks, (),
             [("GND", "B.Cu", (100.3, 100.3, 141.7, 125.7))])
    if variant == "ok":
        make_pro(folder, name, classes=[{"name": "POWER", "track_width": 0.8}],
                 patterns={"+12V": "POWER", "+5V": "POWER", "GND": "POWER"})
        brd = folder / f"{name}.kicad_pcb"  # урок 37: заливка подключает площадки сплошь
        root = sexpr.load(brd)
        for z in sexpr.kids(root, "zone"):
            cp = sexpr.kid(z, "connect_pads")
            if cp is not None and (len(cp) < 2 or cp[1] != "yes"):
                cp.insert(1, "yes")
        brd.write_text(sexpr.dumps(root) + "\n", encoding="utf-8")
        items = ["Входной конденсатор у VIN и GND", "FB вдали от SW", "Ширина силовых дорожек", "Тепловые переходы",
                 "Земля одним куском", "Контрольные точки", "DRC 0", "Сверка со схемой", "Шелкография читается",
                 "Отверстия у края", "Маска между выводами", "Полярность конденсаторов"]
        (folder / "REVIEW_2026-11-30.md").write_text(
            "# Ревью buck5v\n\n| Пункт | Итог | Что сделано |\n| :--- | :---: | :--- |\n" +
            # отметки чередуются: ✓/✗ из урока 19 и похожие ✔/✘, которые часто вставляют из других текстов
            "".join(f"| {t} | {'✓✔✗✘?'[i % 5]} | — |\n" for i, t in enumerate(items)), encoding="utf-8")
    else:
        make_pro(folder, name)
    return folder / f"{name}.kicad_pcb"


STM_PARTS = [
    _P("U1", "MCU_ST_STM32G4:STM32G431KBTx", "STM32G431KBT6", "Package_QFP:LQFP-32_7x7mm_P0.8mm", (127, 101.6)),
    *[_P(f"C{1 + i}", "Device:C", v, C0805, (190.5 + 12.7 * i, 50.8))
      for i, v in enumerate(("100n", "100n", "100n", "10u", "1u"))],
    _P("C6", "Device:C", "100n", C0805, (190.5, 88.9)), _P("R1", "Device:R", "10k", R0805, (203.2, 88.9)),
    _P("R2", "Device:R", "1k", R0805, (215.9, 88.9)),
    _P("D1", "Device:LED", "green", "LED_SMD:LED_0805_2012Metric", (228.6, 88.9)),
    _P("J1", "Connector_Generic:Conn_01x05", "SWD", "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
       (241.3, 127)),
    _P("J2", "Connector_Generic:Conn_01x02", "3V3", HDR2, (190.5, 127)),
    _P("J3", "Connector_Generic:Conn_01x02", "USB", HDR2, (203.2, 127)),
    *[_P(f"TP{1 + i}", "Connector:TestPoint", "TP", TP, (215.9 + 12.7 * i, 152.4)) for i in range(3)],
]
STM_CONNS = {"U1.1": "+3V3", "U1.17": "+3V3", "U1.15": "+3V3", "U1.14": "GND", "U1.16": "GND", "U1.32": "GND",
             "U1.4": "/NRST", "U1.31": "/BOOT0", "U1.23": "/SWDIO", "U1.24": "/SWCLK", "U1.10": "/LED",
             "U1.21": "/USB_D-", "U1.22": "/USB_D+",
             **{f"C{i}.1": "+3V3" for i in range(1, 6)}, **{f"C{i}.2": "GND" for i in range(1, 6)},
             "C6.1": "/NRST", "C6.2": "GND", "R1.1": "/BOOT0", "R1.2": "GND", "R2.1": "/LED", "R2.2": "/LEDA",
             "D1.2": "/LEDA", "D1.1": "GND", "J1.1": "+3V3", "J1.2": "/SWDIO", "J1.3": "/SWCLK", "J1.4": "/NRST",
             "J1.5": "GND", "J2.1": "+3V3", "J2.2": "GND", "J3.1": "/USB_D+", "J3.2": "/USB_D-",
             "TP1.1": "+3V3", "TP2.1": "GND", "TP3.1": "/NRST"}


def stm32min(folder, variant="ok"):
    """Урок 12 и проект 3. variant: ok | bad (нет R1 BOOT0 и C3 VDDA, C1 далеко, USB-пара с переходом).
    4l | 4lbad — четырёхслойная копия stm32min-4l (уроки 15, 16): стек завода, L2 земля, L3 питание,
    класс USB; в 4lbad стек KiCad по умолчанию, земля осталась снизу, переход без земли рядом."""
    folder = _fresh(folder)
    four = variant.startswith("4l")
    bad4 = variant == "4lbad"
    if four:
        variant = "ok"
    name = "stm32min-4l" if four else "stm32min"
    parts = [dict(p) for p in STM_PARTS]
    conns = dict(STM_CONNS)
    if variant == "bad":
        parts = [p for p in parts if p["ref"] not in ("R1", "C3")]
        conns = {k: v for k, v in conns.items() if not k.startswith(("R1.", "C3."))}
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, conns, title=name, flags=("+3V3", "GND"))
    if four:
        make_pro(folder, name, classes=[{"name": "USB", "track_width": 0.3}],
                 patterns=None if bad4 else {"/USB_D*": "USB"})
    else:
        make_pro(folder, name)
    outline = (100, 100, 130, 127)
    place = {"U1": (115, 112, 0, "F"), "C4": (104, 118, 0, "F"), "C5": (108, 122, 0, "F"), "C6": (104, 106, 0, "F"),
             "R1": (104, 109, 0, "F"), "R2": (124, 104, 0, "F"), "D1": (127, 104, 0, "F"), "J1": (127, 113, 0, "F"),
             "J2": (102.5, 112, 0, "F"), "J3": (103, 123, 90, "F"),
             **{f"TP{1 + i}": (113 + 3 * i, 104, 0, "F") for i in range(3)},
             "C1": (104, 102.5, 0, "F"), "C2": (122, 120, 0, "F"), "C3": (115, 120, 0, "F")}
    pads = probe([p for p in parts if p["ref"] == "U1"], conns, su, outline, {"U1": place["U1"]})
    (q1, _), (q17, _), (q15, _) = pads["U1.1"], pads["U1.17"], pads["U1.15"]
    if variant == "ok":
        place["C1"] = (q1[0] - 2.6, q1[1], 90, "F")
    place["C2"] = (q17[0] + 2.6, q17[1], 90, "F")
    place["C3"] = (q15[0], q15[1] + 2.6, 0, "F")
    place = {k: v for k, v in place.items() if any(p["ref"] == k for p in parts)}
    if variant == "ok":
        tracks = [("/USB_D+", "F.Cu", 0.3, [(110, 125), (120, 125)]), ("/USB_D-", "F.Cu", 0.3, [(110, 126), (120, 126)])]
        vias = []
    else:
        tracks = [("/USB_D+", "F.Cu", 0.3, [(110, 125), (123, 125)]), ("/USB_D-", "F.Cu", 0.3, [(110, 126), (120, 126)])]
        vias = [("/USB_D+", (123, 125))]
    if not four:
        make_pcb(folder / f"{name}.kicad_pcb", parts, conns, su, outline, place, tracks, vias)
        return folder / f"{name}.kicad_pcb"
    stack = [("F.SilkS", "Top Silk Screen", None), ("F.Paste", "Top Solder Paste", None),
             ("F.Mask", "Top Solder Mask", 0.01), ("F.Cu", "copper", 0.035), ("dielectric 1", "prepreg", 0.2104),
             ("In1.Cu", "copper", 0.0152), ("dielectric 2", "core", 1.065), ("In2.Cu", "copper", 0.0152),
             ("dielectric 3", "prepreg", 0.2104), ("B.Cu", "copper", 0.035), ("B.Mask", "Bottom Solder Mask", 0.01),
             ("B.Paste", "Bottom Solder Paste", None), ("B.SilkS", "Bottom Silk Screen", None)]
    if bad4:  # стек KiCad по умолчанию
        stack = [(n, t, 0.480066 if t in ("core", "prepreg") else (0.035 if t == "copper" else th))
                 for n, t, th in stack]
    box = (100.3, 100.3, 129.7, 126.7)
    zones = [("GND", "In1.Cu", box), ("+3V3", "In2.Cu", box)] + ([("GND", "B.Cu", box)] if bad4 else [])
    if bad4:
        vias = [("/LED", (121, 104)), ("/USB_D-", (120, 126))]
        tracks = [tracks[0], ("/USB_D-", "F.Cu", 0.3, [(110, 126), (120, 126)]),
                  ("/USB_D-", "B.Cu", 0.3, [(120, 126), (121, 126)])]
    else:
        vias = [("/LED", (121, 104)), ("GND", (121, 106.5))]
    make_pcb(folder / f"{name}.kicad_pcb", parts, conns, su, outline, place, tracks, vias, zones,
             layers=4, stackup=stack)
    return folder / f"{name}.kicad_pcb"


ADC_PARTS = [
    {**_P("U1", "Amplifier_Operational:TLV9062xD", "TLV9062", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", (101.6, 76.2)),
     "unit": 1},
    {**_P("U1", "Amplifier_Operational:TLV9062xD", "TLV9062", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", (101.6, 127)),
     "unit": 2},
    {**_P("U1", "Amplifier_Operational:TLV9062xD", "TLV9062", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", (139.7, 101.6)),
     "unit": 3},
    _P("U2", "Analog_ADC:ADS1115IDGS", "ADS1115", "Package_SO:TSSOP-10_3x3mm_P0.5mm", (190.5, 88.9)),
    _P("D1", "Reference_Voltage:LM4040DBZ-2.5", "LM4040-2.5", "Package_TO_SOT_SMD:SOT-23", (63.5, 152.4)),
    _P("R1", "Device:R", "1k", R0805, (63.5, 50.8)), _P("R2", "Device:R", "19k", R0805, (76.2, 50.8)),
    _P("R3", "Device:R", "1k", R0805, (88.9, 50.8)), _P("R4", "Device:R", "10k", R0805, (228.6, 50.8)),
    _P("R5", "Device:R", "10k", R0805, (241.3, 50.8)), _P("R6", "Device:R", "2.2k", R0805, (50.8, 152.4)),
    _P("C1", "Device:C", "100n", C0805, (215.9, 127)), _P("C2", "Device:C", "100n", C0805, (165.1, 127)),
    _P("C3", "Device:C", "100n", C0805, (228.6, 127)),
    _P("J1", "Connector_Generic:Conn_01x02", "IN", HDR2, (38.1, 76.2)),
    _P("J2", "Connector_Generic:Conn_01x04", "I2C", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
       (254, 88.9)),
]
ADC_CONNS = {"U1.3": "/IN", "U1.2": "/FB", "U1.1": "/AOUT", "U1.5": "/VREFR", "U1.6": "/VREF", "U1.7": "/VREF",
             "U1.8": "+5V", "U1.4": "GND",
             "U2.3": "GND", "U2.1": "GND", "U2.8": "+5V", "U2.9": "/SDA", "U2.10": "/SCL", "U2.4": "/AIN0",
             "U2.5": "/VREF", "D1.1": "/VREFR", "D1.2": "GND",
             "R1.1": "/FB", "R1.2": "/VREF", "R2.1": "/AOUT", "R2.2": "/FB", "R3.1": "/AOUT", "R3.2": "/AIN0",
             "R4.1": "+5V", "R4.2": "/SDA", "R5.1": "+5V", "R5.2": "/SCL", "R6.1": "+5V", "R6.2": "/VREFR",
             "C1.1": "/AIN0", "C1.2": "GND", "C2.1": "+5V", "C2.2": "GND", "C3.1": "+5V", "C3.2": "GND",
             "J1.1": "/IN", "J1.2": "GND", "J2.1": "+5V", "J2.2": "GND", "J2.3": "/SDA", "J2.4": "/SCL"}


def adc16(folder, variant="ok"):
    """Урок 17 и проект 5. variant: ok | bad (I²C через аналоговую зону, длинный вход, АЦП не на границе,
    нет перехода земли у АЦП, конденсаторы далеко)."""
    folder = _fresh(folder)
    name = "adc16"
    parts = [dict(p) for p in ADC_PARTS]
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, ADC_CONNS, title=name, flags=("+5V", "GND"))
    make_pro(folder, name)
    outline = (100, 100, 140, 130)
    ux = 122 if variant == "ok" else 130
    place = {"U1": (112, 112, 0, "F"), "U2": (ux, 112, 0, "F"), "J1": (103, 112, 0, "F"),
             "R1": (108, 105, 0, "F"), "R2": (112, 105, 0, "F"), "R6": (116, 105, 0, "F"), "D1": (116, 122, 0, "F"),
             "R3": (117, 114, 90, "F"), "C1": (119, 119, 0, "F"), "C2": (108, 125, 0, "F"), "C3": (134, 125, 0, "F"),
             "R4": (130, 104, 0, "F"), "R5": (134, 104, 0, "F"), "J2": (137, 110, 0, "F")}
    pads = probe(parts, ADC_CONNS, su, outline, place)
    p8 = pads["U1.8"][0]
    q8 = pads["U2.8"][0]
    if variant == "ok":
        place["C2"] = (p8[0] + 2.4, p8[1] - 1.6, 0, "F")
        place["C3"] = (q8[0] + 2.0, q8[1] + 3.0, 0, "F")
    pads = probe(parts, ADC_CONNS, su, outline, place)
    sda, inp, j1, g3 = pads["U2.9"][0], pads["U1.3"][0], pads["J1.1"][0], pads["U2.3"][0]
    if variant == "ok":
        tracks = [("/SDA", "F.Cu", 0.25, [sda, (sda[0] + 3, sda[1]), (136, sda[1])]),
                  ("/IN", "F.Cu", 0.25, [j1, (inp[0] - 1.5, j1[1]), inp])]
        vias = [("GND", (g3[0] - 1.6, g3[1]))]
    else:
        tracks = [("/SDA", "F.Cu", 0.25, [sda, (sda[0], 127), (110, 127), (110, 126)]),
                  ("/IN", "F.Cu", 0.25, [j1, (j1[0], 127), (inp[0] - 1.5, 127), inp])]
        vias = []
    make_pcb(folder / f"{name}.kicad_pcb", parts, ADC_CONNS, su, outline, place, tracks, vias,
             [("GND", "B.Cu", (100.3, 100.3, 139.7, 129.7))], lines=[("User.Comments", (122, 100), (122, 130))])
    return folder / f"{name}.kicad_pcb"


HB_PARTS = [
    _P("Q1", "Transistor_FET:IRF540N", "IRF540N", "Package_TO_SOT_THT:TO-220-3_Vertical", (101.6, 63.5)),
    _P("Q2", "Transistor_FET:IRF540N", "IRF540N", "Package_TO_SOT_THT:TO-220-3_Vertical", (101.6, 101.6)),
    _P("UD1", "Driver_FET:IR2184", "IR2184", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", (63.5, 76.2)),
    _P("U3", "Amplifier_Current:INA181", "INA181A1", "Package_TO_SOT_SMD:SOT-23-6", (152.4, 127)),
    _P("RS1", "Device:R", "0.05", "Resistor_SMD:R_2512_6332Metric", (127, 127)),
    _P("C1", "Device:C_Polarized", "470u", "Capacitor_THT:CP_Radial_D10.0mm_P5.00mm", (139.7, 50.8)),
    _P("C2", "Device:C", "1u", C1206, (152.4, 50.8)), _P("C3", "Device:C", "1u", C1206, (165.1, 50.8)),
    _P("C4", "Device:C", "1u", C0805, (76.2, 50.8)), _P("C5", "Device:C", "100n", C0805, (38.1, 50.8)),
    _P("D1", "Device:D", "US1J", "Diode_SMD:D_SOD-123", (63.5, 38.1)),
    *[_P(f"TP{1 + i}", "Connector:TestPoint", "TP", TP, (38.1 + 12.7 * i, 165.1)) for i in range(5)],
    _P("J1", "Connector_Generic:Conn_01x04", "PWR", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
       (190.5, 76.2)),
    _P("J2", "Connector_Generic:Conn_01x02", "LOAD", HDR2, (190.5, 114.3)),
    _P("J3", "Connector_Generic:Conn_01x03", "MCU", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
       (25.4, 76.2)),
]
HB_CONNS = {"Q1.2": "+24V", "Q1.1": "/HO", "Q1.3": "/SW", "Q2.2": "/SW", "Q2.1": "/LO", "Q2.3": "/SHUNT",
            "UD1.1": "/PWM", "UD1.2": "/SD", "UD1.3": "GND", "UD1.4": "/LO", "UD1.5": "+12V", "UD1.6": "/SW",
            "UD1.7": "/HO", "UD1.8": "/VB",
            "U3.1": "/ISEN", "U3.2": "GND", "U3.3": "/SHUNT", "U3.4": "GND", "U3.5": "GND", "U3.6": "+5V",
            "RS1.1": "/SHUNT", "RS1.2": "GND", "C1.1": "+24V", "C1.2": "GND", "C2.1": "+24V", "C2.2": "GND",
            "C3.1": "+24V", "C3.2": "GND", "C4.1": "/VB", "C4.2": "/SW", "C5.1": "+12V", "C5.2": "GND",
            "D1.2": "+12V", "D1.1": "/VB",
            "TP1.1": "/SW", "TP2.1": "/HO", "TP3.1": "/LO", "TP4.1": "/ISEN", "TP5.1": "GND",
            "J1.1": "+24V", "J1.2": "+12V", "J1.3": "+5V", "J1.4": "GND", "J2.1": "/SW", "J2.2": "+24V",
            "J3.1": "/PWM", "J3.2": "/SD", "J3.3": "/ISEN"}
HB_DRU = """(version 1)
(rule "HV_clearance"
  (constraint clearance (min 1.0mm))
  (condition "A.hasNetclass('HV_FLOAT') && !B.hasNetclass('HV_FLOAT')"))
(rule "HV_creepage"
  (constraint creepage (min 1.5mm))
  (condition "A.hasNetclass('HV_FLOAT') && !B.hasNetclass('HV_FLOAT')"))
"""
HB_SPEC = """board:
  name: halfbridge
net_classes:
  - {name: POWER, nets: ["+24V", "/SW", "GND"], track_mm: 0.8}
hot_loops:
  - {name: hf_loop, path: [C2, Q1, Q2, RS1], max_area_mm2: 60}
kelvin:
  - {shunt: RS1, amp: U3}
decoupling:
  - {ic: UD1, cap: C5, max_mm: 3}
"""


def halfbridge(folder, variant="ok"):
    """Урок 18 и проекты 6, 7. variant: ok | bad (драйвер и INA181 далеко, отводы разной длины,
    SW тонкая, нет HV_FLOAT, правил и спецификации)."""
    folder = _fresh(folder)
    name = "halfbridge"
    parts = [dict(p) for p in HB_PARTS]
    su = make_sch(folder / f"{name}.kicad_sch", name, parts, HB_CONNS, title=name, flags=("+24V", "GND"))
    outline = (100, 100, 150, 135)
    place = {"Q1": (110, 108, 0, "F"), "Q2": (122, 108, 0, "F"), "C1": (106, 124, 0, "F"), "C2": (116, 103, 0, "F"),
             "C3": (116, 113, 0, "F"), "UD1": (118, 121, 0, "F"), "C4": (124, 117, 0, "F"), "C5": (113, 125, 0, "F"),
             "D1": (124, 125, 0, "F"), "RS1": (138, 125, 0, "F"), "U3": (138, 119, 0, "F"),
             **{f"TP{1 + i}": (104 + 5 * i, 132, 0, "F") for i in range(5)},
             "J1": (147, 104, 0, "F"), "J2": (142, 104, 0, "F"), "J3": (133, 104, 0, "F")}
    if variant == "bad":
        place.update({"UD1": (140, 131, 0, "F"), "U3": (146, 109, 0, "F")})
    pads = probe(parts, HB_CONNS, su, outline, place)
    p3, p4 = pads["U3.3"][0], pads["U3.4"][0]
    r1, r2 = pads["RS1.1"][0], pads["RS1.2"][0]
    jog = 2.0 if variant == "ok" else 4.0
    tracks = [("/SHUNT", "F.Cu", 0.25, [p3, (p3[0], p3[1] + 2.0), (r1[0] + 0.5, p3[1] + 2.0), (r1[0] + 0.5, r1[1])]),
              ("GND", "F.Cu", 0.25, [p4, (p4[0], p4[1] + jog), (r2[0] - 0.5, p4[1] + jog), (r2[0] - 0.5, r2[1])]),
              ("+24V", "F.Cu", 1.0, [pads["Q1.2"][0], pads["C2.1"][0]]),
              ("/SW", "F.Cu", 1.0 if variant == "ok" else 0.5, [pads["Q1.3"][0], pads["Q2.2"][0]])]
    make_pcb(folder / f"{name}.kicad_pcb", parts, HB_CONNS, su, outline, place, tracks)
    if variant == "ok":
        make_pro(folder, name, classes=[{"name": "POWER", "track_width": 0.8}, {"name": "HV_FLOAT", "track_width": 0.8}],
                 patterns={"+24V": "POWER", "GND": "POWER", "/SW": "HV_FLOAT", "/VB": "HV_FLOAT", "/HO": "HV_FLOAT"})
        (folder / f"{name}.kicad_dru").write_text(HB_DRU, encoding="utf-8")
        (folder / "constraint_spec.yaml").write_text(HB_SPEC, encoding="utf-8")
    else:
        make_pro(folder, name, classes=[{"name": "POWER", "track_width": 0.8}], patterns={"+24V": "POWER"})
    return folder / f"{name}.kicad_pcb"


BUILDERS = {"urok-0-4": urok_0_4, "blinky555": blinky555, "blinky555-smd": blinky555_smd, "pic": pic_copy,
            "usb3v3": usb3v3, "buck5v": buck5v, "stm32min": stm32min, "adc16": adc16, "halfbridge": halfbridge}

if __name__ == "__main__":
    what, dest = sys.argv[1], sys.argv[2]
    var = sys.argv[3] if len(sys.argv) > 3 else None
    from lesson_fixtures4 import BUILDERS4  # уроки 21–39
    BUILDERS.update(BUILDERS4)
    print(BUILDERS[what](dest, var) if var else BUILDERS[what](dest))
