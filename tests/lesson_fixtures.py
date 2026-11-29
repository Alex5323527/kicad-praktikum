"""Эталонные проекты уроков для самопроверки автопроверки (запускать Python из KiCad 10).

Строит в указанной папке проект так, как его сделал бы ученик по уроку:
схему (из штатных символов KiCad, соединения — символами питания и метками на концах
выводов), плату (pcbnew: футпринты, контур, дорожки, полигон), файлы Gerber.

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

POWER = {"VCC", "GND", "+9V"}


def uid():
    return Q(str(uuid.uuid4()))


# --- символы ---------------------------------------------------------------------

_LIBS = {}


def lib_symbol(lib_id):
    """Символ из штатной библиотеки, развёрнутый (extends → полное описание), имя lib:name."""
    lib, nm = lib_id.split(":")
    if lib not in _LIBS:
        _LIBS[lib] = sexpr.load(share_dir() / "symbols" / f"{lib}.kicad_sym")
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


def pins(sym):
    """{номер: (x, y)} — концы выводов в координатах символа (единица 1)."""
    out = {}
    for sub in sexpr.kids(sym, "symbol"):
        parts = str(sub[1]).rsplit("_", 2)
        if len(parts) == 3 and parts[1] not in ("0", "1"):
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


def sch_symbol(lib_id, ref, value, fp, at, root, project, sym_uuid):
    x, y = at
    ls = lib_symbol(lib_id)
    node = ["symbol", ["lib_id", Q(lib_id)], ["at", f"{x:g}", f"{y:g}", "0"], ["unit", "1"],
            ["exclude_from_sim", "no"], ["in_bom", str(sexpr.val(ls, "in_bom", "yes"))],
            ["on_board", str(sexpr.val(ls, "on_board", "yes"))], ["dnp", "no"],
            ["uuid", Q(sym_uuid)],
            _prop("Reference", ref, (x + 2, y - 3)), _prop("Value", value, (x + 2, y + 3)),
            _prop("Footprint", fp, (x, y), hide=True), _prop("Datasheet", "", (x, y), hide=True)]
    for n in pins(lib_symbol(lib_id)):
        node.append(["pin", Q(n), ["uuid", uid()]])
    node.append(["instances", ["project", Q(project), ["path", Q("/" + root),
                                                      ["reference", Q(ref)], ["unit", "1"]]]])
    return node


def make_sch(path, project, parts, conns, title="", flags=("VCC", "GND")):
    """parts: [{ref, lib, value, fp, at}]; conns: {"R1.1": "VCC"}. Возвращает {ref: uuid символа}."""
    root = str(uuid.uuid4())
    used = {}
    body = []
    uuids = {}
    npwr = 0
    for p in parts:
        used[p["lib"]] = lib_symbol(p["lib"])
        su = str(uuid.uuid4())
        uuids[p["ref"]] = su
        body.append(sch_symbol(p["lib"], p["ref"], p["value"], p.get("fp", ""), p["at"], root, project, su))
    flagged = set()
    for pin, net in conns.items():
        ref, num = pin.split(".")
        part = next(p for p in parts if p["ref"] == ref)
        px, py = pins(used[part["lib"]])[num]
        x, y = part["at"][0] + px, part["at"][1] - py
        if net in POWER:
            for lib_id, val in ([("power:" + net, net)] +
                                ([("power:PWR_FLAG", "PWR_FLAG")] if net in flags and net not in flagged else [])):
                used[lib_id] = lib_symbol(lib_id)
                npwr += 1
                body.append(sch_symbol(lib_id, f"#PWR{npwr:02d}" if "FLAG" not in lib_id else f"#FLG{npwr:02d}",
                                       val, "", (x, y), root, project, str(uuid.uuid4())))
            flagged.add(net)
        else:
            body.append(["label", Q(net.lstrip("/")), ["at", f"{x:g}", f"{y:g}", "0"],
                         ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "bottom"]],
                         ["uuid", uid()]])
    doc = ["kicad_sch", ["version", "20260101"], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
           ["uuid", Q(root)], ["paper", Q("A4")], ["title_block", ["title", Q(title)], ["date", Q("2026-11-29")]],
           ["lib_symbols"] + list(used.values())] + body + \
          [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]], ["embedded_fonts", "no"]]
    Path(path).write_text(sexpr.dumps(doc) + "\n", encoding="utf-8")
    return uuids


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

def make_pcb(path, parts, conns, sym_uuids, outline, place, tracks=(), vias=(), zones=(), texts=(), refs=None):
    """place: {ref: (x, y, угол, сторона 'F'|'B')}; tracks: [(net, слой, ширина, [(x,y), ...])]."""
    import pcbnew
    board = pcbnew.BOARD()
    nets = {}
    for n in sorted(set(conns.values())):
        ni = pcbnew.NETINFO_ITEM(board, n)
        board.Add(ni)
        nets[n] = ni
    fpdir = share_dir() / "footprints"
    mm = pcbnew.FromMM
    for p in parts:
        if not p.get("fp"):
            continue
        lib, nm = p["fp"].split(":")
        fp = pcbnew.FootprintLoad(str(fpdir / f"{lib}.pretty"), nm)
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
    if zones:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(path), board)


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
    texts = [("blinky555 rev A 2026-11-29", "F.Silkscreen", (127, 132.6), 1.0)]
    make_pcb(folder / f"{name}.kicad_pcb", parts, B_CONNS, su, (100, 100, 150, 135), place, tracks, (),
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
    return folder / f"{name}.kicad_pcb"


if __name__ == "__main__":
    what, dest = sys.argv[1], sys.argv[2]
    var = sys.argv[3] if len(sys.argv) > 3 else "ok"
    print({"urok-0-4": urok_0_4, "blinky555": blinky555}[what](dest, var))
