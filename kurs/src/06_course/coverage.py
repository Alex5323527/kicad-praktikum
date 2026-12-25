#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Полнота курса: каждый раздел документации KiCad 10 приписан к уроку.

  python coverage.py fetch    скачать оглавления docs.kicad.org -> coverage_toc.json
  python coverage.py          проверить и записать COVERAGE.md (код 1, если есть дыры)

Карта MAP: у каждого руководства список (с какого раздела, номер урока); урок действует
до следующей записи. Раздела нет в оглавлении — ошибка (документация изменилась).
"""
import html
import json
import re
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOC = HERE / "coverage_toc.json"
URL = "https://docs.kicad.org/10.0/en/{0}/{0}.html"

# уроки, которых ещё нет; названия готовых берутся из part*.md
PLANNED = {
    "0.1": "Что такое плата: материалы, слои, термины, как её делают",
    "0.2": "Компоненты и чтение даташита",
    "0.3": "От идеи к ТЗ: требования, блок-схема, выбор деталей",
    "0.4": "Первая плата за вечер (сквозной пример)",
    "21": "Проект в порядке: файлы, шаблоны, архивы, Git, менеджер плагинов",
    "22": "Большая схема: иерархия, шины, классы цепей",
    "23": "Свои символы", "24": "Свои футпринты и 3D-модели",
    "25": "Моделирование SPICE", "26": "Варианты сборки, BOM и поля",
    "27": "Повторное использование: блоки, многоканальность, группы, массивы",
    "28": "Механика: контур, 3D, STEP, обмен с MCAD",
    "29": "Текстовые переменные и выражения, настройка KiCad под себя",
    "30": "Jobsets, командная строка, скрипты и API",
    "31": "Импорт из других САПР", "32": "Форматки, чертежи, ГОСТ",
    "33": "Производство: панель, Gerber, IPC-2581, ODB++, приёмка",
    "34": "Монтаж: паста, пайка, автомат, DFA", "35": "Запуск и отладка платы",
    "36": "ЭМС: глубже, измерения, испытания", "37": "Тепловое проектирование", "38": "СВЧ-основы: калькулятор, линии",
    "39": "Ревизии, ремонт, сопровождение", "40": "Итоговый проект",
}

MAP = {
    "getting_started_in_kicad": [
        ("Introduction to KiCad 10.0", "1"), ("Basic concepts and workflow", "0.1"), ("First time setup", "1"),
        ("Tutorial Part 1: Project", "0.4"), ("Tutorial part 2: schematic", "2"), ("Bill of materials", "26"),
        ("Tutorial part 3: circuit board", "4"), ("Placing footprints", "5"), ("Routing tracks", "6"),
        ("Placing copper zones", "7"), ("Design rule checking", "8"), ("3D viewer", "28"), ("Fabrication outputs", "8"),
        ("Tutorial part 4: custom symbols and footprints", "23"), ("Creating new footprints", "24"),
        ("Where to go from here", "40")],
    "introduction": [("Welcome", "1")],
    "kicad": [
        ("Introduction", "1"), ("Using the KiCad project manager", "21"), ("Importing a project from another EDA tool", "31"),
        ("Project backups and autosave", "21"), ("Jobsets", "30"), ("Project templates", "21"),
        ("KiCad preferences", "1"), ("Version control preferences", "21"), ("Data collection preferences", "1"),
        ("Plugins preferences", "30"), ("Maintenance preferences", "1")],
    "eeschema": [
        ("Introduction to the KiCad Schematic Editor", "2"), ("Buses", "22"), ("Power symbols", "2"), ("Net classes", "22"),
        ("Graphics and text", "2"), ("Opening legacy schematics", "31"), ("Multiple sheets and hierarchical schematics", "22"),
        ("Inspecting a schematic", "2"), ("Assigning Footprints", "3"), ("Forward and back annotation", "4"),
        ("Generating Outputs", "32"), ("Generating a bill of materials", "26"), ("Generating a Netlist", "30"),
        ("Design variants", "26"), ("Symbols and Symbol Libraries", "3"), ("Creating and editing symbols", "23"),
        ("Importing schematics from other applications", "31"), ("Design blocks", "27"), ("Simulator", "25"),
        ("Advanced Topics", "21"), ("Text variables#2", "29"), ("Database Libraries", "21"), ("Custom Netlist and BOM Formats", "26"),
        ("Actions reference", "2")],
    "pcbnew": [
        ("Introduction to the KiCad PCB Editor", "4"), ("Net highlighting", "6"), ("Left toolbar display controls", "4"),
        ("Configuring board stackup and physical parameters", "15"), ("Configuring text and graphics", "4"),
        ("Configuring design rules", "13"), ("Embedding files", "4"), ("Working with footprints", "5"),
        ("Working with pads", "24"), ("Working with zones", "7"), ("Routing tracks and vias", "6"),
        ("Routing differential pairs", "16"), ("Teardrops", "6"),
        ("Backdrills and hole post-machining (counterbores/countersinks)", "33"), ("Graphics and text", "8"),
        ("Rule areas (keepouts)", "13"), ("Locking", "5"), ("Arrays", "27"), ("Using reference images", "28"),
        ("Pin and gate swapping", "6"), ("Forward and back annotation", "4"), ("Inspecting a board", "8"),
        ("3D Viewer", "28"), ("Net inspector", "16"), ("Importing boards from other EDA tools", "31"),
        ("Generating outputs", "8"), ("IPC-2581", "33"), ("Component placement (position) files", "34"),
        ("Footprint reports", "33"), ("Bill of Materials", "26"), ("Printing", "32"), ("Specctra DSN", "20"),
        ("GenCAD", "33"), ("VRML", "28"), ("Footprint association (CMP) files", "3"), ("Hyperlynx", "16"),
        ("Design variants", "26"), ("Footprints and footprint libraries", "3"), ("Creating and editing footprints", "24"),
        ("Multichannel layout", "27"), ("Advanced topics", "29"), ("Graphical design rule editor", "13"), ("Scripting", "30"), ("IDF component outlines", "28"),
        ("Actions reference", "6")],
    "gerbview": [("Introduction to GerbView", "33")],
    "pl_editor": [("Introduction to the KiCad Drawing Sheet Editor", "32")],
    "pcb_calculator": [("Introduction", "14"), ("RF-Attenuators", "38"), ("E-Series", "0.2"), ("TransLine", "16"),
                       ("Via Size", "14"), ("Electrical Spacing", "18"), ("Board-Classes", "33")],
    "cli": [("Introduction to the KiCad Command-Line Interface", "30")],
}

# темы, которых нет в документации KiCad, но есть в курсах, книгах и вузовских чек-листах
EXTRA = [
    ("Устройство платы, FR-4, кольцо, паста, панель, pick-and-place", "KiCad Like a Pro, ч. 1 и 5; SparkFun PCB Basics", "0.1"),
    ("Требования, блок-схема, выбор деталей, сведение BOM", "Phil's Lab / FEDEVEL; MIT IAP", "0.3"),
    ("Как читать даташит", "Phil's Lab / FEDEVEL; MIT IAP", "0.2"),
    ("Базовые компоненты и типовые узлы", "MIT IAP, лекции 2–4", "0.2"),
    ("Графика схемы и печать на листе формата, основная надпись", "ТУСУР, работы 1–2", "32"),
    ("Плата на STM32 целиком: питание, SWD, USB, кварц", "ТУСУР, работа 2; Phil's Lab", "12"),
    ("Аналоговые цепи, АЦП/ЦАП, опорное напряжение", "Phil's Lab / FEDEVEL", "17"),
    ("Моделирование узлов до платы", "MIT IAP, лаб. 2; Phil's Lab (LTspice)", "25"),
    ("Силовая разводка", "MIT IAP, лекция 7", "18"), ("Быстрые сигналы", "MIT IAP, лекция 8", "16"),
    ("Изготовление и сборка своими руками", "MIT IAP, лекция 9, лаб. 7", "34"),
    ("Мелкие проекты «от и до»: питание, матрица LED, логгер на МК", "KiCad Like a Pro, Advanced", "40"),
    ("Git-репозиторий платы", "KiCad Like a Pro, Advanced", "21"),
    ("Чек-лист перед заказом, печать 1:1, контрольные точки", "UIUC ECE445, Purdue ECE477", "19"),
    ("Обратный ток, земля", "Hartley, Ott", "9"), ("Целостность сигналов и питания", "Bogatin, Johnson", "16"),
    ("Тепло: полигоны, переходы, расчёт", "IPC-2152, аппноуты TI/ST", "37"),
    ("Включение новой платы и поиск неисправности", "UIUC ECE445", "35"),
]
REQUIRED = ["Зачем", "Пример", "Практика", "Проверьте себя"]  # обязательные части каждого урока


def fetch():
    out = {}
    for name in MAP:
        req = urllib.request.Request(URL.format(name), headers={"User-Agent": "Mozilla/5.0"})
        text = urllib.request.urlopen(req, timeout=90).read().decode("utf-8", "replace")
        out[name] = [[int(lv), html.unescape(re.sub(r"<[^>]+>", "", h)).strip()]
                     for lv, h in re.findall(r"<h([23])[^>]*>(.*?)</h\1>", text, re.S)]
        print(name, len(out[name]))
    TOC.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8", newline="\n")


def assign(toc):
    """{урок: [(руководство, раздел)]}, ошибки карты."""
    res, errors = defaultdict(list), []
    for name, heads in toc.items():
        starts, seen = dict(MAP[name]), defaultdict(int)
        used, lesson = set(), None
        for _, h in heads:
            seen[h] += 1
            key = h if seen[h] == 1 else f"{h}#{seen[h]}"
            if key in starts:
                lesson = starts[key]
                used.add(key)
            elif f"{h}#2" in starts and seen[h] == 1:
                pass  # первое вхождение наследует текущий урок
            if lesson is None:
                errors.append(f"{name}: «{h}» без урока")
            else:
                res[lesson].append((name, h))
        errors += [f"{name}: в оглавлении нет раздела «{k}»" for k in starts if k not in used]
    return res, errors


def sections():
    """({урок: текст}, {урок: название}) из Markdown-файлов курса."""
    out, names = {}, {}
    for f in sorted(HERE.glob("part*.md")):
        text = f.read_text(encoding="utf-8")
        marks = list(re.finditer(r"^## (Урок|Проект) ([\d.]+?)\. (.*)$", text, re.M))
        for i, m in enumerate(marks):
            if m.group(1) == "Урок":
                out[m.group(2)] = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
                names[m.group(2)] = m.group(3).strip()
    return out, names


def status(text):
    if text is None:
        return "нет урока", REQUIRED
    missing = [p for p in REQUIRED if not re.search(rf"^(?:\*\*|#+ ){p}", text, re.M)]
    words = len(text.split())
    return (f"готов, {words} слов" if not missing and words >= 900 else f"дополнить, {words} слов"), missing


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["fetch"]:
        return fetch()
    toc = json.loads(TOC.read_text(encoding="utf-8"))
    res, errors = assign(toc)
    secs, names = sections()
    lessons = dict(sorted({**PLANNED, **names}.items(), key=lambda x: [int(d) for d in x[0].split(".")]))
    errors += [f"карта ссылается на урок {n}, которого нет" for n in res if n not in lessons]
    errors += [f"тема «{t}» ссылается на урок {n}, которого нет" for t, _, n in EXTRA if n not in lessons]
    total = sum(len(v) for v in toc.values())
    out = ["# Полнота курса", "",
           "> Файл создаёт `python coverage.py`, руками не править. Слева — уроки, справа — какие разделы",
           "> документации KiCad 10 (docs.kicad.org) и темы других курсов урок обязан закрыть.", "",
           f"Разделов документации: **{total}**, приписано к урокам: **{sum(map(len, res.values()))}**.", "",
           "| Урок | Состояние | Не хватает частей | Разделов KiCad |", "| :--- | :--- | :--- | ---: |"]
    ready = 0
    for n, title in lessons.items():
        st, missing = status(secs.get(n))
        ready += st.startswith("готов")
        out.append(f"| {n}. {title} | {st} | {', '.join(missing) or '—'} | {len(res[n])} |")
    out.insert(6, f"Уроков готово в новом формате: **{ready} из {len(lessons)}**.")
    out += ["", "## Темы из других курсов и книг", "", "| Тема | Где встречается | Урок |", "| :--- | :--- | :--- |"]
    out += [f"| {t} | {s} | {n} |" for t, s, n in EXTRA]
    out += ["", "## Разделы документации по урокам", ""]
    for n in lessons:
        if res[n]:
            by = defaultdict(list)
            for man, h in res[n]:
                by[man].append(h)
            out.append(f"**Урок {n}.** " + "; ".join(f"`{m}`: " + ", ".join(hs) for m, hs in by.items()) + "\n")
    (HERE / "COVERAGE.md").write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    for e in errors:
        print("ДЫРА:", e)
    print(f"разделов {total}, приписано {sum(map(len, res.values()))}, уроков готово {ready}/{len(lessons)}, дыр {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
