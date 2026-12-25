"""Автопроверка уроков 21–39 (части 4–5 курса: KiCad в глубину, производство). Без pcbnew.

Проекты узнаются по имени:
  blinky555      — уроки 21 (шаблон, архив, Git), 25 В (модель NE555), 28 (STEP), 29 (переменные),
                   30 (набор заданий), 32 (форматки), 33 (IPC-2581, fab/rev_A), 35 (протокол
                   запуска), 39 (метка rev_A, CHANGELOG);
  stm32min       — уроки 22 (листы, повтор листа, шина), 26 (поля, перечень, варианты), 36 (защита USB);
  pcm1808        — уроки 23 (свой символ) и 24 (своё посадочное место);
  rcfilter       — урок 25 А (RC-фильтр для моделирования);
  копия multichannel_mixer — урок 27 (Repeat Layout);
  blinky555-smd  — урок 34 (файлы сборки);
  buck5v         — урок 37 (тепловая площадка).

Уроки 31 (импорт из чужой САПР), 38 (ВЧ) и 40 (итоговый проект) по файлам курса не
проверить: проект у каждого свой. Их пункты — в окне задания как «проверьте сами».

Git проверяется по файлам папки .git (журнал logs/HEAD, метки refs/tags): программа git
для этого не нужна — KiCad 10 работает с Git сам.
"""
import csv
import json
import os
import re
from pathlib import Path

from . import sexpr
from .lessons import (C, DEFAULT_RULES, Need, c_erc, dist, need_pcb, need_sch, same_value)
from .lessons_part2 import (DRC0, PAR, UNR0, _files, _gnd, _is_c, _is_r, _mcu, _nets, _p4, _refs,
                            c_bom_file, c_pos_file, expand_refs, p4_thermal)

# --- общие помощники ---------------------------------------------------------------------


def template_dir():
    """Папка шаблонов пользователя (KICAD_USER_TEMPLATE_DIR)."""
    env = os.environ.get("KICAD_USER_TEMPLATE_DIR")
    if env:
        return Path(env)
    cfg = Path(os.environ.get("APPDATA", "")) / "kicad" / "10.0" / "kicad_common.json"
    try:
        v = json.loads(cfg.read_text(encoding="utf-8")).get("environment", {}).get("vars", {}) or {}
        if v.get("KICAD_USER_TEMPLATE_DIR"):
            return Path(v["KICAD_USER_TEMPLATE_DIR"])
    except (OSError, ValueError, AttributeError):
        pass
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "KiCad" / "10.0" / "template"


def _git_dir(folder):
    for d in [folder] + list(folder.parents):
        g = d / ".git"
        if g.is_dir():
            return g
        if g.is_file():  # рабочая копия-подмодуль: в файле путь к настоящей папке
            m = re.match(r"gitdir:\s*(.+)", g.read_text(encoding="utf-8", errors="replace").strip())
            if m:
                p = Path(m.group(1))
                return p if p.is_absolute() else (d / p).resolve()
    return None


def _git_commits(g):
    log = g / "logs" / "HEAD"
    if not log.exists():
        return 0
    return sum(1 for ln in log.read_text(encoding="utf-8", errors="replace").splitlines()
               if "\tcommit" in ln)


def _git_tag(g, tag):
    if (g / "refs" / "tags" / tag).exists():
        return True
    packed = g / "packed-refs"
    return packed.exists() and any(ln.strip().endswith("refs/tags/" + tag)
                                   for ln in packed.read_text(encoding="utf-8", errors="replace").splitlines())


def _sch_files(prj):
    return sorted(prj.folder.glob("*.kicad_sch"))


def _sch_text(prj):
    return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in _sch_files(prj))


def _texts(prj):
    """Тексты платы на шелкографии (свои надписи и поля посадочных мест)."""
    out = [t["text"] for t in prj.board().texts if "Silk" in t["layer"]]
    return out


def _file_rule(patterns, label, how, depth=1, must=None):
    """Есть файл по шаблону (и в нём есть строки must)."""
    def f(prj):
        files = _files(prj, patterns, depth=depth)
        if not files:
            return False, f"нет {label} — {how}"
        if must:
            text = files[0].read_text(encoding="utf-8", errors="replace")
            miss = [m for m in must if not re.search(m, text, re.I)]
            if miss:
                return False, f"{files[0].name}: нет {', '.join(miss)}"
        return True, f"{files[0].name}"
    return f


# --- урок 21: шаблон, архив, Git -------------------------------------------------------------

def l21_template(prj):
    t = template_dir() / "zavod-2sloya"
    if not t.is_dir():
        return False, f"нет шаблона {t}"
    pros = list(t.glob("*.kicad_pro"))
    bad = []
    if not pros:
        bad.append("нет .kicad_pro")
    if not (t / "meta" / "info.html").exists():
        bad.append("нет meta/info.html")
    if not (t / ".gitignore").exists():
        bad.append("нет .gitignore")
    if pros:
        try:
            rules = json.loads(pros[0].read_text(encoding="utf-8"))["board"]["design_settings"]["rules"]
        except (OSError, ValueError, KeyError, TypeError):
            rules = {}
        if not any(k in rules and abs(float(rules[k]) - v) > 1e-6 for k, v in DEFAULT_RULES.items()):
            bad.append("в шаблоне правила KiCad по умолчанию, а не завода")
    return (False, f"{t}: " + "; ".join(bad)) if bad else (True, f"шаблон {t} с правилами завода")


def l21_archive(prj):
    import zipfile
    zips = list(prj.folder.glob("*.zip")) + list(prj.folder.parent.glob("*.zip"))
    for z in sorted(zips, key=lambda p: -p.stat().st_mtime):
        try:
            names = {Path(n).name for n in zipfile.ZipFile(z).namelist()}
        except (OSError, zipfile.BadZipFile):
            continue
        if {f"{prj.base}.kicad_pro", f"{prj.base}.kicad_pcb", f"{prj.base}.kicad_sch"} <= names:
            return True, f"архив проекта {z.name}"
    return False, "архива проекта нет (окно проекта → Файл → Архивировать проект; File → Archive Project, zip рядом с проектом)"


def l21_git(prj):
    g = _git_dir(prj.folder)
    if g is None:
        return False, "проект не под Git (окно проекта → Git → создать новый репозиторий; Git → Initialize)"
    n = _git_commits(g)
    return (n >= 2), f"коммитов в журнале: {n}" + ("" if n >= 2 else " (нужно от 2)")


# --- урок 22: листы, повтор листа, шина -------------------------------------------------------

def _sheets(prj):
    need_sch(prj)
    root = sexpr.load(prj.sch_path)
    return [(str(sexpr.prop(s, "Sheetname", "")), str(sexpr.prop(s, "Sheetfile", ""))) for s in sexpr.kids(root, "sheet")]


def l22_sheets(prj):
    sh = _sheets(prj)
    names = {n.upper() for n, _ in sh}
    miss = [n for n in ("POWER", "MCU", "USB") if n not in names]
    return (False, f"листов {len(sh)}; нет листов: {', '.join(miss)}") if miss else \
        (True, "листы POWER, MCU, USB")


def l22_repeat(prj):
    sh = _sheets(prj)
    files = {}
    for n, f in sh:
        files.setdefault(f, []).append(n)
    rep = {f: ns for f, ns in files.items() if len(ns) >= 3}
    if not rep:
        return False, "нет листа, вставленного трижды (один файл листа — три листа на схеме)"
    f, ns = next(iter(rep.items()))
    return True, f"{f} вставлен {len(ns)} раза: {', '.join(ns)}"


def l22_bus(prj):
    need_sch(prj)
    if not re.search(r"PA\[0\.\.7\]", _sch_text(prj)):
        return False, "нет шины PA[0..7] (метка шины на схеме)"
    nets = prj.net().nets
    miss = [f"PA{i}" for i in range(8) if not any(re.search(rf"(^|/)PA{i}$", n) for n in nets)]
    return (False, f"нет отдельных цепей: {', '.join(miss)}") if miss else (True, "шина PA[0..7] — 8 отдельных цепей")


# --- урок 23: свой символ ---------------------------------------------------------------------

PCM_TYPES = {"3": "power_in", "4": "power_in", "2": "power_in", "5": "power_in", "13": "input", "14": "input",
             "6": "input", "10": "input", "11": "input", "12": "input", "1": "passive", "9": "output",
             "7": "bidirectional", "8": "bidirectional"}


def _mysyms(prj):
    f = prj.folder / "my_symbols.kicad_sym"
    if not f.exists():
        raise Need(f"нет библиотеки {f.name} в папке проекта")
    return {str(s[1]): s for s in sexpr.kids(sexpr.load(f), "symbol")}


def l23_symbol(prj):
    syms = _mysyms(prj)
    s = syms.get("PCM1808")
    if s is None:
        return False, "в my_symbols нет символа PCM1808"
    pins = {str(sexpr.val(p, "number")): str(p[1]) for p in sexpr.walk(s, "pin")}
    bad = []
    if sorted(pins, key=lambda x: int(x) if x.isdigit() else 99) != [str(i) for i in range(1, 15)]:
        bad.append(f"выводы {', '.join(sorted(pins))} — нужно 1…14")
    wrong = [f"{n}: {pins[n]} (нужно {t})" for n, t in PCM_TYPES.items() if n in pins and pins[n] != t]
    if wrong:
        bad.append("типы: " + "; ".join(wrong[:4]))
    if str(sexpr.prop(s, "Reference", "")) != "U":
        bad.append("приставка обозначения не U")
    for fld in ("Footprint", "Datasheet"):
        if not str(sexpr.prop(s, fld, "")).strip():
            bad.append(f"пустое поле {fld}")
    table = prj.folder / "sym-lib-table"
    if not table.exists() or "my_symbols" not in table.read_text(encoding="utf-8"):
        bad.append("my_symbols нет в таблице библиотек проекта (sym-lib-table)")
    return (False, "; ".join(bad)) if bad else (True, "PCM1808: 14 выводов, типы по таблице, U, посадочное место и техническое описание")


def l23_derived(prj):
    s = _mysyms(prj).get("PCM1808-Q1")
    if s is None:
        return False, "нет символа PCM1808-Q1"
    return (str(sexpr.val(s, "extends", "")) == "PCM1808"), "PCM1808-Q1 производный от PCM1808" \
        if str(sexpr.val(s, "extends", "")) == "PCM1808" else "PCM1808-Q1 не производный (нет extends PCM1808)"


def l23_multi(prj):
    for name, s in _mysyms(prj).items():
        units = {str(x[1]).rsplit("_", 2)[-2] for x in sexpr.kids(s, "symbol") if str(x[1]).count("_") >= 2}
        units.discard("0")
        if len(units) >= 3:
            return True, f"{name}: {len(units)} части"
    return False, "в my_symbols нет символа из трёх частей (два ОУ и питание)"


# --- урок 24: своё посадочное место -------------------------------------------------------------------

FP24 = "TI_PW-14_PCM1808"


def _myfp(prj):
    f = prj.folder / "my_footprints.pretty" / f"{FP24}.kicad_mod"
    if not f.exists():
        raise Need(f"нет посадочного места my_footprints.pretty/{FP24}.kicad_mod")
    return sexpr.load(f)


def l24_fp(prj):
    root = _myfp(prj)
    pads = []
    for p in sexpr.kids(root, "pad"):
        x, y, _ = sexpr.xy(p)
        sz = sexpr.kid(p, "size")
        pads.append({"num": str(p[1]), "type": str(p[2]), "shape": str(p[3]), "x": x, "y": y,
                     "w": float(sz[1]), "h": float(sz[2])})
    bad = []
    if len(pads) != 14 or sorted(p["num"] for p in pads) != sorted(str(i) for i in range(1, 15)):
        bad.append(f"площадок {len(pads)}, нужны 1…14")
    if any(p["type"] != "smd" or p["shape"] != "roundrect" for p in pads):
        bad.append("не все площадки SMD со скруглением (roundrect)")
    if any({round(p["w"], 2), round(p["h"], 2)} != {1.5, 0.45} for p in pads):
        bad.append("размер площадок не 1.5 × 0.45 мм")
    by = {p["num"]: p for p in pads}
    if len(by) == 14 and not bad:
        left = [by[str(i)] for i in range(1, 8)]
        right = [by[str(i)] for i in range(8, 15)]
        dy = [b["y"] - a["y"] for a, b in zip(left, left[1:])] + [a["y"] - b["y"] for a, b in zip(right, right[1:])]
        if any(abs(d - 0.65) > 0.005 for d in dy):
            bad.append("шаг не 0.65 мм или нумерация не против часовой стрелки (1–7 сверху вниз слева, 8–14 снизу вверх справа)")
        if abs(abs(right[0]["x"] - left[0]["x"]) - 5.8) > 0.01 or left[0]["x"] > right[0]["x"]:
            bad.append("между центрами рядов не 5.8 мм (вывод 1 — слева)")
    attr = sexpr.kid(root, "attr")
    if not attr or "smd" not in [str(a) for a in attr[1:]]:
        bad.append("тип посадочного места не SMD (Свойства посадочного места → Тип; Footprint Properties → Type)")
    layers = {str(sexpr.val(g, "layer", "")) for k in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc")
              for g in sexpr.kids(root, k)}
    for ly in ("F.CrtYd", "F.Fab", "F.SilkS"):
        if ly not in layers and ly.replace("SilkS", "Silkscreen") not in layers:
            bad.append(f"нет графики на {ly}")
    table = prj.folder / "fp-lib-table"
    if not table.exists() or "my_footprints" not in table.read_text(encoding="utf-8"):
        bad.append("my_footprints нет в таблице библиотек проекта (fp-lib-table)")
    return (False, "; ".join(bad)) if bad else (True, f"{FP24}: 14 площадок 1.5 × 0.45 мм, шаг 0.65 мм, ряды через 5.8 мм, двор, метки")


def l24_model(prj):
    m = sexpr.kid(_myfp(prj), "model")
    return (True, f"3D: {Path(str(m[1])).name}") if m and "TSSOP-14" in str(m[1]) else \
        (False, "к посадочному месту не подключена STEP-модель TSSOP-14")


def l24_board(prj):
    need_pcb(prj)
    need_sch(prj)
    net = prj.net()
    u = [r for r, c in net.comps.items() if c["lib"].endswith(":PCM1808")]
    if not u:
        return False, "в схеме нет символа my_symbols:PCM1808"
    if net.comps[u[0]]["footprint"] != f"my_footprints:{FP24}":
        return False, f"{u[0]}: посадочное место {net.comps[u[0]]['footprint'] or 'не назначено'}, нужно my_footprints:{FP24}"
    fp = prj.board().fp(u[0])
    return (True, f"{u[0]} на плате со своим посадочным местом") if fp else (False, f"{u[0]} нет на плате: F8")


# --- урок 25: моделирование -------------------------------------------------------------------

def l25_rc(prj):
    need_sch(prj)
    net = prj.net()
    bad = []
    if not any(same_value(net.comps[r]["value"], 1e3) for r in _refs(net, _is_r)):
        bad.append("нет R 1 кОм")
    if not any(same_value(net.comps[r]["value"], 159e-9) for r in _refs(net, _is_c)):
        bad.append("нет C 159 нФ")
    if not [r for r, c in net.comps.items() if c["lib"].startswith("Simulation_SPICE:")]:
        bad.append("нет источника из библиотеки Simulation_SPICE")
    if not re.search(r"\.ac\s", _sch_text(prj)):
        bad.append("нет директивы .ac на схеме")
    return (False, "; ".join(bad)) if bad else (True, "R 1 кОм, C 159 нФ, источник синуса, анализ .ac")


def l25_ne555(prj):
    need_sch(prj)
    net = prj.net()
    us = net.by_part("NE555P") + net.by_part("NE555D")
    if not us:
        return False, "в схеме нет NE555"
    fl = net.comps[us[0]]["fields"]
    lib = fl.get("Sim.Library", "")
    if not lib or not fl.get("Sim.Name"):
        return False, f"у {us[0]} нет модели: Simulation Model → модель из файла (поля Sim.Library и Sim.Name)"
    path = Path(lib.replace("${KIPRJMOD}", str(prj.folder)))
    if not path.is_absolute():
        path = prj.folder / path
    if not path.exists():
        return False, f"файла модели {lib} нет — положите его в папку проекта"
    if not re.search(r"\.tran\s", _sch_text(prj)):
        return False, "модель подключена, но на схеме нет директивы .tran"
    return True, f"{us[0]}: модель {fl.get('Sim.Name')} из {path.name}, анализ .tran"


# --- урок 26: поля, перечень, варианты ----------------------------------------------------------

def _bom_parts(net):
    return {r: c for r, c in net.comps.items() if not r.startswith(("#", "TP", "H"))}


def l26_fields(prj):
    need_sch(prj)
    net = prj.net()
    parts = _bom_parts(net)
    no_mpn = sorted(r for r, c in parts.items() if not c["fields"].get("MPN", "").strip())
    no_v = sorted(r for r in _refs(net, _is_c) if r in parts and not parts[r]["fields"].get("Voltage", "").strip())
    bad = []
    if no_mpn:
        bad.append(f"без MPN: {', '.join(no_mpn[:6])}" + (" …" if len(no_mpn) > 6 else ""))
    if no_v:
        bad.append(f"конденсаторы без Voltage: {', '.join(no_v[:6])}")
    return (False, "; ".join(bad)) if bad else (True, f"MPN у всех {len(parts)} деталей, Voltage у конденсаторов")


def _csv(path):
    try:
        return list(csv.reader(path.open(encoding="utf-8", errors="replace")))
    except (OSError, csv.Error):
        return []


def l26_bom(prj):
    for f in _files(prj, ["*.csv"], depth=1):
        rows = _csv(f)
        if not rows:
            continue
        head = [h.strip().lower() for h in rows[0]]
        if not all(any(k in h for h in head) for k in ("ref", "value", "footprint", "mpn", "q")):
            continue
        iv, ifp = next(i for i, h in enumerate(head) if "value" in h), next(i for i, h in enumerate(head) if "footprint" in h)
        iq = next(i for i, h in enumerate(head) if h.startswith("q"))
        ir = next(i for i, h in enumerate(head) if "ref" in h)
        keys = [(r[iv], r[ifp]) for r in rows[1:] if len(r) > max(iv, ifp)]
        dup = {k for k in keys if keys.count(k) > 1}
        if dup:
            return False, f"{f.name}: одинаковые детали в разных строках: {', '.join(v for v, _ in list(dup)[:3])}"
        bad = [r[ir] for r in rows[1:] if len(r) > max(iq, ir) and r[iq].strip().isdigit()
               and int(r[iq]) != len(expand_refs(r[ir]))]
        if bad:
            return False, f"{f.name}: количество не совпадает с обозначениями: {', '.join(bad[:3])}"
        return True, f"{f.name}: Refs, Value, Footprint, MPN, Qty; одинаковые детали одной строкой"
    return False, "нет перечня CSV с колонками Refs, Value, Footprint, MPN, Qty"


def l26_variants(prj):
    need_sch(prj)
    net, u, n = _mcu(prj)
    usb = sorted(r for r, c in net.comps.items() if r != u and not r.startswith("#") and
                 (_nets(net, r) & {n["21"], n["22"]}) and c["lib"].split(":")[-1].startswith(("Conn", "USB_")))
    if not usb:
        return False, "не найден разъём USB (деталь на цепях выводов 21 и 22)"
    full = [f for f in _files(prj, ["*full*.csv"], depth=1)]
    nou = [f for f in _files(prj, ["*no_usb*.csv"], depth=1)]
    if not full or not nou:
        return False, "нужны два перечня: …full….csv и …no_usb….csv (${VARIANT} в имени файла)"

    def has(f, ref):
        for row in _csv(f)[1:]:
            line = ",".join(row)
            if ref in expand_refs(line):
                return "dnp" not in line.lower()
        return False
    bad = [f"в {full[0].name} нет {r}" for r in usb if not has(full[0], r)]
    bad += [f"в {nou[0].name} есть {r}" for r in usb if has(nou[0], r)]
    return (False, "; ".join(bad)) if bad else (True, f"{', '.join(usb)}: есть в full, нет (или DNP) в no_usb")


# --- урок 27: Repeat Layout ---------------------------------------------------------------------

def l27_repeat(prj):
    need_pcb(prj)
    b = prj.board()
    ch = {}
    for fp in b.fps:
        sn = str(sexpr.val(fp["node"], "sheetname", ""))
        path = str(sexpr.val(fp["node"], "path", ""))
        m = re.match(r"^/(CH\d+)/$", sn)
        if m and path:
            ch.setdefault(m.group(1), {})[path.rsplit("/", 1)[-1]] = fp
    if len(ch) < 4:
        return False, f"каналов на плате {len(ch)}, нужно 4 (CH1–CH4)"
    ref = ch["CH1"] if "CH1" in ch else next(iter(ch.values()))
    keys = sorted(ref)
    a0 = ref[keys[0]]
    worst, bad = 0.0, []
    for name, fps in sorted(ch.items()):
        if keys[0] not in fps:
            bad.append(f"{name}: нет детали образца")
            continue
        o = fps[keys[0]]
        for k in keys:
            if k not in fps:
                continue
            dx = (ref[k]["pos"][0] - a0["pos"][0]) - (fps[k]["pos"][0] - o["pos"][0])
            dy = (ref[k]["pos"][1] - a0["pos"][1]) - (fps[k]["pos"][1] - o["pos"][1])
            worst = max(worst, abs(dx), abs(dy))
            if abs(dx) > 0.05 or abs(dy) > 0.05:
                bad.append(f"{name}: {fps[k]['ref']} не как в образце")
                break
    return (False, "; ".join(bad[:4]) + " (Repeat Layout)") if bad else \
        (True, f"{len(ch)} канала расставлены одинаково (расхождение до {worst:.3f} мм)")


# --- уроки 28–30 ---------------------------------------------------------------------------------

def l28_step(prj):
    files = _files(prj, ["*.step", "*.stp", "*.STEP"], depth=1)
    if not files:
        return False, "нет STEP-файла платы (Файл → Экспорт → STEP; File → Export → STEP) в папке проекта"
    head = files[0].read_text(encoding="utf-8", errors="replace")[:200]
    return ("ISO-10303" in head), f"{files[0].name}" + ("" if "ISO-10303" in head else ": это не STEP")


BUILTIN_VARS = {"REVISION", "ISSUE_DATE", "CURRENT_DATE", "PROJECTNAME", "FILENAME", "FILEPATH", "SHEETNAME",
                "SHEETPATH", "LAYER", "VARIANT", "COMPANY", "TITLE", "PAPER", "KICAD_VERSION", "VCSHASH",
                "VCSSHORTHASH", "BOARD_NAME", "#", "##", "NETNAME", "NETCLASS", "REFERENCE", "VALUE",
                "FOOTPRINT_NAME", "FOOTPRINT_LIBRARY"} | {f"COMMENT{i}" for i in range(1, 10)}


def _vars(prj):
    return (prj.pro().get("text_variables") or {})


def l29_vars(prj):
    need_pcb(prj)
    v = _vars(prj)
    bad = []
    if "VERSION" not in v:
        bad.append("нет переменной VERSION (Файл → Параметры платы → Текстовые переменные; File → Board Setup → Text Variables)")
    if not any("${VERSION}" in t for t in _texts(prj)):
        bad.append("на шелкографии нет ${VERSION}")
    if "${VERSION}" not in _sch_text(prj):
        bad.append("в схеме нет ${VERSION}")
    return (False, "; ".join(bad)) if bad else (True, f"VERSION = {v['VERSION']} на плате и в схеме")


def l29_resolved(prj):
    need_pcb(prj)
    names = set(_vars(prj)) | BUILTIN_VARS
    used = {m for t in _texts(prj) for m in re.findall(r"\$\{([^}]+)\}", t)}
    if not used:
        return False, "на шелкографии нет надписи с переменными (строка ревизии из урока)"
    bad = sorted(u for u in used if u not in names and not u.startswith(("DRC_", "ERC_")) and ":" not in u)
    return (False, "не подставятся: " + ", ".join("${" + b + "}" for b in bad)) if bad else \
        (True, "все переменные на шелкографии известны: " + ", ".join(sorted(used)))


def _jobset(prj):
    files = _files(prj, ["*.kicad_jobset"], depth=1)
    if not files:
        raise Need("набора заданий (*.kicad_jobset) ещё нет")
    try:
        return files[0].name, json.loads(files[0].read_text(encoding="utf-8"))
    except ValueError:
        return files[0].name, {}


def l30_archive(prj):
    name, js = _jobset(prj)
    types = {j.get("type") for j in js.get("jobs") or []}
    outs = {o.get("type") for o in js.get("outputs") or []}
    bad = []
    if "pcb_drc" not in types:
        bad.append("нет задания DRC (иначе выпуск не провалится на сломанной плате)")
    if "archive" not in outs:
        bad.append("назначение не архив (место назначения «Архив», Archive)")
    if not {"pcb_export_gerbers", "pcb_export_drill"} <= types:
        bad.append("нет Gerber или сверловки")
    return (False, f"{name}: " + "; ".join(bad)) if bad else (True, f"{name}: DRC, Gerber, сверловка → архив")


def l30_execute(prj):
    name, js = _jobset(prj)
    ok = any(j.get("type") == "special_execute" for j in js.get("jobs") or [])
    return ok, f"{name}: " + ("есть задание Execute Command" if ok else "нет задания Execute Command")


# --- урок 32: форматки ---------------------------------------------------------------------------

def _sheet_file(prj, part):
    return str(((prj.pro().get(part) or {}).get("page_layout_descr_file")) or "")


def l32_gost(prj):
    need_sch(prj)
    bad = []
    wks = _sheet_file(prj, "schematic")
    root = sexpr.load(prj.sch_path)
    if "gost" not in wks.lower():
        bad.append("у схемы не ГОСТ-форматка (Файл → Параметры листа → gost_landscape.kicad_wks; File → Page Settings)")
    tb = sexpr.kid(root, "title_block") or ["title_block"]
    if not str(sexpr.val(tb, "title", "")).strip():
        bad.append("пустое название")
    if not str(sexpr.val(tb, "company", "")).strip():
        bad.append("пустая организация")
    if not [c for c in sexpr.kids(tb, "comment") if len(c) > 2 and str(c[2]).strip()]:
        bad.append("пустые графы обозначения и разработчика (Comment)")
    if not _files(prj, ["*.pdf"], depth=1):
        bad.append("нет PDF схемы")
    return (False, "; ".join(bad)) if bad else (True, "ГОСТ-форматка, поля заполнены, PDF есть")


def l32_own(prj):
    files = [f for f in _files(prj, ["*.kicad_wks"], depth=1)]
    if not files:
        return False, "нет своей форматки .kicad_wks в папке проекта"
    f = files[0]
    if "${REVISION}" not in f.read_text(encoding="utf-8", errors="replace"):
        return False, f"{f.name}: нет графы ${{REVISION}}"
    used = [p for p in ("schematic", "pcbnew") if _sheet_file(prj, p).endswith(f.name)]
    return (bool(used)), f"{f.name} с ${{REVISION}}" + (f", подключена ({', '.join(used)})" if used else
                                                      ", но не подключена в Page Settings")


# --- уроки 33–39 ----------------------------------------------------------------------------------

def l33_ipc(prj):
    for f in _files(prj, ["*.xml", "*.cvg"], depth=2):
        if "IPC-2581" in f.read_text(encoding="utf-8", errors="replace")[:4000]:
            return True, f"{f.name}"
    return False, "нет файла IPC-2581 (Файл → Файлы для производства → IPC-2581; File → Fabrication Outputs → IPC-2581)"


def l33_fab(prj):
    d = prj.folder / "fab" / "rev_A"
    if not d.is_dir():
        return False, f"нет папки {d}"
    files = [x.name for x in d.rglob("*") if x.is_file()]
    ok = any(re.search(r"\.(gbr|g[tb][lospa]|gm\d+|drl|zip)$", x, re.I) for x in files)
    return ok, f"fab/rev_A: файлов {len(files)}" + ("" if ok else " — но нет Gerber или zip")


def l36_esd(prj):
    need_sch(prj)
    net, u, n = _mcu(prj)
    pair = {n["21"], n["22"]}
    tvs = [r for r, c in net.comps.items() if c["lib"].startswith("Power_Protection:") and pair <= _nets(net, r)]
    if not tvs:
        return False, "нет защиты USB (символ из библиотеки Power_Protection на цепях D+ и D−)"
    conn = [r for r in net.comps if r not in tvs and r != u and not r.startswith("#") and pair <= _nets(net, r)]
    if not conn:
        return True, f"{tvs[0]} на D+ и D−; разъёма в схеме нет — расстояние не проверить"
    need_pcb(prj)
    b = prj.board()
    ft, fc = b.fp(tvs[0]), b.fp(conn[0])
    if not ft or not fc:
        raise Need(f"{tvs[0]} или {conn[0]} ещё нет на плате")
    d = dist(ft["pos"], fc["pos"])
    return (d <= 10.0), f"{tvs[0]} в {d:.1f} мм от {conn[0]}" + ("" if d <= 10 else " (поставьте у самого разъёма, ≤ 10 мм)")


def l37_solid(prj):
    need_pcb(prj)
    net, u, n = _p4(prj)
    fp = prj.board().fp(u)
    if fp is None:
        raise Need(f"{u} ещё нет на плате")
    pad = next((p for p in sexpr.kids(fp["node"], "pad") if str(p[1]) == "9" and str(p[2]) == "smd"), None)
    if pad is not None and str(sexpr.val(pad, "zone_connect", "")) == "2":
        return True, "площадка 9 подключена к заливке сплошь (соединение с зоной — сплошное, Zone connection: Solid)"
    zones = [z for z in sexpr.kids(prj.board().root, "zone") if _gnd(str((sexpr.kid(z, "net") or ["", ""])[-1]))]
    solid = [z for z in zones if (sexpr.kid(z, "connect_pads") or ["", ""])[1:2] == ["yes"]]
    if solid:
        return True, "заливка GND подключает площадки сплошь"
    return False, "площадка 9 подключена через термобарьер: Свойства контактной площадки → Соединение с зоной: сплошное (Pad Properties → Zone connection → Solid)"


def l39_tag(prj):
    g = _git_dir(prj.folder)
    if g is None:
        return False, "проект не под Git"
    return (_git_tag(g, "rev_A")), "метка rev_A есть" if _git_tag(g, "rev_A") else "метки rev_A нет (git tag rev_A)"


# --- описание уроков --------------------------------------------------------------------------

PART4 = [
    {"project": "blinky555", "lesson": "21", "title": "Проект в порядке: шаблоны, архивы, Git", "tasks": [
        {"key": "А", "title": "Свой шаблон", "required": True, "checks": [
            C("Шаблон zavod-2sloya с правилами завода", l21_template,
              "Окно проекта → Файл → Сохранить как (File → Save As) в KICAD_USER_TEMPLATE_DIR\\zavod-2sloya; meta/info.html, .gitignore."),
        ]},
        {"key": "Б", "title": "Архив", "required": True, "checks": [
            C("Архив проекта", l21_archive, "Окно проекта → Файл → Архивировать проект (File → Archive Project)."),
        ]},
        {"key": "В", "title": "Git", "required": False, "checks": [
            C("Под Git, не меньше двух коммитов", l21_git, "Окно проекта → Git: создать репозиторий (Initialize), затем дважды «Закоммитить» (Commit)."),
        ]}],
     "manual": ["А. Новый проект из шаблона создаётся, правила завода на месте.",
                "Б. Распакованный архив открывается, net-классы на месте.", "Г. Тема из PCM включена."]},
    {"project": "stm32min", "lesson": "22", "title": "Большая схема: листы, иерархия, шины", "tasks": [
        {"key": "А", "title": "Разбить на листы", "required": True, "checks": [
            C("Листы POWER, MCU, USB", l22_sheets, "Разместить → Иерархический лист (Place → Hierarchical Sheet); связи иерархическими метками."),
            C("ERC: 0 ошибок", c_erc(False), "«Синхронизировать выводы листа и иерархические метки» (Sync Sheet Pins), затем ERC."), PAR,
        ]},
        {"key": "Б", "title": "Повторить лист", "required": True, "checks": [
            C("Один лист вставлен трижды", l22_repeat, "Три листа с одним файлом (Sheetfile)."),
        ]},
        {"key": "В", "title": "Шина", "required": True, "checks": [
            C("Шина PA[0..7] — 8 цепей", l22_bus, "Метка шины PA[0..7], входы шины к выводам 5–12."),
        ]}],
     "manual": ["Г. Область правил с меткой класса POWER — класс цепей виден в окне «Параметры платы» (Board Setup) после F8."]},
    {"project": "pcm1808", "lesson": "23", "title": "Свои символы", "tasks": [
        {"key": "А", "title": "Символ PCM1808", "required": True, "checks": [
            C("PCM1808: выводы, типы, поля", l23_symbol,
              "Проектная библиотека my_symbols; типы выводов по таблице урока; поля Footprint и Datasheet."),
        ]},
        {"key": "В", "title": "Производный символ", "required": True, "checks": [
            C("PCM1808-Q1 производный", l23_derived, "Редактор символов → Наследовать от существующего символа (Symbol Editor → Derive from Existing Symbol), образец — PCM1808."),
        ]},
        {"key": "Г", "title": "Составной символ", "required": False, "checks": [
            C("Символ из трёх частей", l23_multi, "Новый символ, «Кол-во частей» (Number of units) = 3: два ОУ и питание."),
        ]}],
     "manual": ["А. Проверка символа (Symbol Checker) без замечаний.",
                "Б. ERC жаловался на неподключённые входы, а не на питание."]},
    {"project": "pcm1808", "lesson": "24", "title": "Свои посадочные места и 3D-модели", "tasks": [
        {"key": "А", "title": "TSSOP-14 по техническому описанию", "required": True, "checks": [
            C("Посадочное место TI_PW-14_PCM1808 по размерам", l24_fp,
              "Площадки 1.5 × 0.45 мм со скруглёнными углами (roundrect), шаг 0.65 мм, расстояние между рядами 5.8 мм, двор, метки вывода 1, тип SMD."),
        ]},
        {"key": "Б", "title": "3D-модель", "required": True, "checks": [
            C("STEP-модель TSSOP-14", l24_model, "Свойства посадочного места → 3D-модели (Footprint Properties → 3D Models): TSSOP-14_4.4x5mm_P0.65mm.step."),
        ]},
        {"key": "Г", "title": "Привязать", "required": True, "checks": [
            C("PCM1808 на плате со своим посадочным местом", l24_board, "Назначьте my_footprints:TI_PW-14_PCM1808, F8."),
            DRC0,
        ]}],
     "manual": ["А. Проверка посадочного места (Footprint Checker) без замечаний.", "Б. Модель стоит ровно на площадках.",
                "В. Сравнение с мастером посадочных мест."]},
    {"project": "rcfilter", "lesson": "25", "title": "Моделирование SPICE: RC-фильтр", "tasks": [
        {"key": "А", "title": "RC-фильтр", "required": True, "checks": [
            C("R 1 кОм, C 159 нФ, источник, .ac", l25_rc, "Источник VSIN из Simulation_SPICE, директива .ac."),
        ]}],
     "manual": ["А. Точка −3 дБ около 1000 Гц.", "Б. Демо sallen_key: −3 дБ около 1 кГц, объяснено, почему не 1.6.",
                "В — на проекте blinky555.", "Г. .param R=1M — проверено, что получилось."]},
    {"project": "blinky555", "lesson": "25", "title": "Моделирование SPICE: мигалка", "tasks": [
        {"key": "В", "title": "Мигалка", "required": True, "checks": [
            C("Модель NE555 из файла и анализ .tran", l25_ne555,
              "«Модель симуляции» (Simulation Model) → из файла (модель производителя в папке проекта), директива .tran 5 с."),
        ]}],
     "manual": ["В. Частота модели около 1 Гц, как в расчёте урока 0.2."]},
    {"project": "stm32min", "lesson": "26", "title": "Варианты сборки, BOM и поля", "tasks": [
        {"key": "А", "title": "Поля", "required": True, "checks": [
            C("MPN у всех деталей, Voltage у конденсаторов", l26_fields, "Таблица полей (Symbol Fields Table)."),
        ]},
        {"key": "Б", "title": "Перечень", "required": True, "checks": [
            C("Перечень CSV: Refs, Value, Footprint, MPN, Qty", l26_bom,
              "«Сформировать перечень элементов» (Generate Bill of Materials): группировка по Value и Footprint, колонки по уроку."),
        ]},
        {"key": "В", "title": "Варианты", "required": True, "checks": [
            C("Перечни full и no_usb", l26_variants, "Варианты full и no_usb; имя файла bom_${VARIANT}.csv."),
        ]}],
     "manual": ["А. Номиналы записаны одинаково (100n, а не 0.1u).", "Г. Перечень с --exclude-dnp и без сравнён."]},
    {"project": "multichannel_mixer-unrouted", "lesson": "27", "title": "Повторное использование: «Повторить разводку»",
     "tasks": [{"key": "А", "title": "«Повторить разводку» (Repeat Layout)", "required": True, "checks": [
         C("Четыре канала расставлены одинаково", l27_repeat, "Образец — канал CH1, затем «Повторить разводку» (Repeat Layout) на CH2–CH4."),
         DRC0, UNR0, PAR,
     ]}],
     "manual": ["Б. Изменение образца появилось во всех каналах.", "В. Массив из 8 светодиодов с шагом 5 мм.",
                "Г. Блок питания проекта 2 вставляется со схемой и разводкой."]},
    {"project": "blinky555", "lesson": "28", "title": "Механика: STEP", "tasks": [
        {"key": "А", "title": "STEP проекта 1", "required": True, "checks": [
            C("STEP платы в папке проекта", l28_step, "Файл → Экспорт → STEP (File → Export → STEP)."),
        ]}],
     "manual": ["А. Все детали на месте в просмотрщике STEP.", "Б. Контур по чертежу корпуса.",
                "В. Запас по высоте записан."]},
    {"project": "blinky555", "lesson": "29", "title": "Текстовые переменные", "tasks": [
        {"key": "А", "title": "Переменные", "required": True, "checks": [
            C("VERSION на плате и в схеме", l29_vars, "Файл → Параметры платы → Текстовые переменные (File → Board Setup → Text Variables): VERSION; ${VERSION} на шелкографии и в схеме."),
        ]},
        {"key": "Б", "title": "Надпись ревизии", "required": True, "checks": [
            C("Все переменные на шелкографии подставятся", l29_resolved, "Строка ревизии из урока."),
        ]}],
     "manual": ["В. ${DRC_ERROR …} дал нарушение в DRC и исчез вместе с текстом.", "Г. Своя клавиша назначена."]},
    {"project": "blinky555", "lesson": "30", "title": "Наборы заданий и командная строка", "tasks": [
        {"key": "А", "title": "Набор заданий", "required": True, "checks": [
            C("DRC, Gerber, сверловка → архив", l30_archive, "Список заданий (jobset): задания DRC, Gerber, сверловка; место назначения — «Архив» (Archive)."),
        ]},
        {"key": "В", "title": "Своя команда", "required": False, "checks": [
            C("Задание «Особое: Выполнить команду» (Execute Command)", l30_execute, "«Добавить новое задание» → «Особое: Выполнить команду» (Add New Job → Special: Execute Command)."),
        ]}],
     "manual": ["А. При сломанном DRC выпуск проваливается.", "Б. kicad-cli jobset run --stop-on-error даёт то же."]},
    {"project": "blinky555", "lesson": "32", "title": "Форматки и чертежи", "tasks": [
        {"key": "А", "title": "ГОСТ-рамка", "required": True, "checks": [
            C("ГОСТ-форматка, поля, PDF", l32_gost, "Файл → Параметры листа (Page Settings): gost_landscape.kicad_wks, поля основной надписи; Файл → Чертить → PDF (File → Plot → PDF)."),
        ]},
        {"key": "Б", "title": "Своя форматка", "required": True, "checks": [
            C("Своя .kicad_wks с ${REVISION}, подключена", l32_own, "Редактор форматных рамок (Drawing Sheet Editor); Файл → Параметры листа (File → Page Settings) → файл форматки."),
        ]}],
     "manual": ["В. На сборочном чертеже видны контур, детали и размеры."]},
    {"project": "blinky555", "lesson": "33", "title": "Производство: IPC-2581, файлы заказа", "tasks": [
        {"key": "Б", "title": "IPC-2581", "required": True, "checks": [
            C("Файл IPC-2581", l33_ipc, "Файл → Файлы для производства → IPC-2581 (File → Fabrication Outputs → IPC-2581)."),
        ]},
        {"key": "Г", "title": "Файлы заказа", "required": False, "checks": [
            C("Отправленные файлы в fab/rev_A", l33_fab, "Скопируйте zip, отправленный заводу, в fab/rev_A."),
        ]}],
     "manual": ["А. Каждый слой в GerbView: «ок» или замечание.", "В. Размеры панелей 2 × 2 записаны."]},
    {"project": "blinky555-smd", "lesson": "34", "title": "Монтаж: файлы сборки", "tasks": [
        {"key": "Б", "title": "Файлы сборки", "required": True, "checks": [
            C("Файл координат со всеми SMD-деталями", c_pos_file, "Файл → Файлы для производства → Расположение компонентов (File → Fabrication Outputs → Component Placement)."),
            C("Перечень деталей (BOM)", c_bom_file, "Инструменты → Сформировать перечень элементов (BOM) (Tools → Generate Bill of Materials)."),
        ]}],
     "manual": ["А. Плата собрана без перемычек припоя, по полярности.", "Б. В предпросмотре завода повороты верные.",
                "В. Площадка у большого полигона — с термобарьером."]},
    {"project": "blinky555", "lesson": "35", "title": "Запуск и отладка платы", "tasks": [
        {"key": "А", "title": "Протокол запуска", "required": True, "checks": [
            C("Протокол ZAPUSK.md в папке проекта", _file_rule(["ZAPUSK*.md", "zapusk*.md"], "ZAPUSK.md",
                                                               "протокол по шагам урока", must=["питан", "частот|функц"]),
              "Осмотр, сопротивление, питание 50 мА, напряжения, функция — по строке на шаг."),
        ]},
        {"key": "Б", "title": "Шаблон протокола", "required": False, "checks": [
            C("ZAPUSK.md в шаблоне zavod-2sloya", lambda p: ((template_dir() / "zavod-2sloya" / "ZAPUSK.md").exists(),
                                                             str(template_dir() / "zavod-2sloya" / "ZAPUSK.md")),
              "Положите шаблон протокола в шаблон проекта (урок 21)."),
        ]}],
     "manual": ["В. Неисправность найдена по признакам.", "Г. Фронт с длинной землёй щупа и с пружиной сравнён."]},
    {"project": "stm32min", "lesson": "36", "title": "ЭМС: защита разъёма", "tasks": [
        {"key": "Б", "title": "Защита USB", "required": True, "checks": [
            C("Защитные диоды на D+ и D− у разъёма", l36_esd, "Power_Protection:USBLC6-2SC6 у разъёма USB, ≤ 10 мм."),
        ]}],
     "manual": ["А. Аудит ЭМС: по каждому пункту решение.", "В. Решение по корпусу записано."]},
    {"project": "buck5v", "lesson": "37", "title": "Тепловое проектирование", "tasks": [
        {"key": "Б", "title": "Медь и переходы", "required": True, "checks": [
            C("Тепловые переходы под площадкой", p4_thermal, "Посадочное место …_ThermalVias или переходы на площадке 9."),
            C("Площадка подключена сплошь", l37_solid, "Свойства контактной площадки → Соединение с зоной: сплошное (Pad Properties → Zone connection: Solid)."),
        ]}],
     "manual": ["А. Таблица «деталь — мощность — как посчитано».", "В. Tверх, P, TJ и запас записаны."]},
    {"project": "blinky555", "lesson": "39", "title": "Ревизии и сопровождение", "tasks": [
        {"key": "А", "title": "Метка ревизии", "required": True, "checks": [
            C("Метка rev_A в Git", l39_tag, "git tag rev_A на коммите заказа."),
        ]},
        {"key": "Г", "title": "CHANGELOG", "required": True, "checks": [
            C("CHANGELOG.md с rev A и rev B", _file_rule(["CHANGELOG.md"], "CHANGELOG.md", "журнал изменений",
                                                         depth=0, must=[r"rev[ _]?A", r"rev[ _]?B"]),
              "Разделы rev A и rev B."),
        ]}],
     "manual": ["Б. «Обновить схему из платы» (Update Schematic from PCB) перенесла номинал и посадочное место.", "В. Обозначения идут по плате по порядку."]},
]
