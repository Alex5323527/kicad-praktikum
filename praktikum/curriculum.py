"""Программа практикума: эталонные платы, модули, уровни и порядок заданий.

Порядок построен «от простого к сложному»:
  1) одна ошибка известного типа, с подсказкой места (уровень 1);
  2) одна ошибка известного типа, место надо найти (уровень 2);
  3) одна ошибка, тип не назван (уровень 3);
  4) две ошибки, типы названы (4) → не названы (5);
  5) три ошибки (6), четыре–пять со смесью «инженерных» (7), «найди все» — число скрыто (8).
Типы ошибок открываются по модулям в порядке уроков курса.
"""
from .defects import REGISTRY

# Эталоны — демо-проекты из установки KiCad 10 (папка share/kicad/demos).
# tier: 1 — маленькая 2-слойная, 2 — средняя, 3 — большая/многослойная.
BOARDS = [
    {"key": "ecc83", "dir": "ecc83", "pcb": "ecc83-pp.kicad_pcb", "tier": 1,
     "about": "ламповый предусилитель на ECC83, выводные детали, 2 слоя"},
    {"key": "sonde", "dir": "sonde xilinx", "pcb": "sonde xilinx.kicad_pcb", "tier": 1,
     "about": "кабель-программатор Xilinx, 2 слоя"},
    {"key": "pic", "dir": "pic_programmer", "pcb": "pic_programmer.kicad_pcb", "tier": 1,
     "about": "программатор PIC, 2 слоя"},
    {"key": "interf", "dir": "interf_u", "pcb": "interf_u.kicad_pcb", "tier": 2,
     "about": "интерфейсная плата, 2 слоя"},
    {"key": "hier", "dir": "complex_hierarchy", "pcb": "complex_hierarchy.kicad_pcb", "tier": 2,
     "about": "иерархическая схема, 2 слоя"},
    {"key": "stickhub", "dir": "stickhub", "pcb": "StickHub.kicad_pcb", "tier": 2,
     "about": "USB-хаб, SMD, 2 слоя"},
    {"key": "coldfire", "dir": "kit-dev-coldfire-xilinx_5213", "pcb": "kit-dev-coldfire-xilinx_5213.kicad_pcb",
     "tier": 3, "about": "отладочная плата ColdFire + Xilinx, 4 слоя"},
    {"key": "video", "dir": "video", "pcb": "video.kicad_pcb", "tier": 3, "about": "видеоплата, 4 слоя"},
]

MODULES = [
    {"key": "m1", "title": "Модуль 1. Трассировка и DRC", "lessons": "уроки 6–8",
     "defects": ["unrouted", "dangling_track", "dangling_via", "silk_on_pad"]},
    {"key": "m2", "title": "Модуль 2. Посадочные места и зазоры", "lessons": "уроки 3–4",
     "defects": ["wrong_footprint", "clearance"]},
    {"key": "m3", "title": "Модуль 3. Полигоны и земля", "lessons": "уроки 7, 9",
     "defects": ["zone_missing", "ground_cut"]},
    {"key": "m4", "title": "Модуль 4. Питание и развязка", "lessons": "уроки 10, 14",
     "defects": ["decoupling_far", "thin_power"]},
    {"key": "m5", "title": "Модуль 5. Что найдут завод и монтажник", "lessons": "уроки 4, 5, 7, 8",
     "defects": ["annular_ring", "courtyard_overlap", "pad_no_zone", "ref_on_copper"]},
]

# Прогресс ученика и «начать заново» привязаны к номеру задания. Поэтому задания 001–134
# (версии до 2026-12-31: модули 1–4 и итоговые) должны остаться прежними: их состав строится
# по этим десяти типам в этом порядке, а модуль 5 получает номера со 135-го и встаёт в программу
# перед итоговыми заданиями. Новые типы ошибок — только в новые номера.
FIRST_TYPES = ["unrouted", "dangling_track", "dangling_via", "clearance", "silk_on_pad",
               "zone_missing", "thin_power", "wrong_footprint", "decoupling_far", "ground_cut"]
FIRST_MODULES = 4

LEVELS = {
    1: "одна ошибка; тип и место подсказаны",
    2: "одна ошибка; тип назван, место найдите сами",
    3: "одна ошибка; тип не назван",
    4: "две ошибки; типы названы",
    5: "две ошибки; типы не названы",
    6: "три ошибки; типы не названы",
    7: "четыре–пять ошибок, есть «инженерные» (DRC их не видит)",
    8: "найдите все ошибки: сколько их — не сказано",
}


def _boards(tier_max):
    return [b["key"] for b in BOARDS if b["tier"] <= tier_max]


def build():
    """Список заданий по порядку. Каждое: id, module, level, defects, boards (кандидаты), seed.
    Порядок: модули 1–5, затем итоговые; номера 001–134 — как до появления модуля 5."""
    out = []
    n = 0

    def add(module, level, defects, tier, seed):
        nonlocal n
        n += 1
        out.append({"id": f"{n:03d}", "module": module, "level": level, "defects": defects,
                    "boards": _boards(tier), "seed": seed})

    def module_tasks(m):
        for d in m["defects"]:
            for i in range(3):
                add(m["key"], 1, [d], 1, 100 + i)
            for i in range(3):
                add(m["key"], 2, [d], 2, 200 + i)
            for i in range(2):
                add(m["key"], 3, [d], 2, 300 + i)
        ds = m["defects"]
        pairs = [[a, b] for i, a in enumerate(ds) for b in ds[i + 1:]] or [[ds[0], ds[0]]]
        for i in range(4):
            add(m["key"], 4, pairs[i % len(pairs)], 2, 400 + i)
        for i in range(4):
            add(m["key"], 5, pairs[(i + 1) % len(pairs)], 3, 500 + i)

    for m in MODULES[:FIRST_MODULES]:
        module_tasks(m)
    basic = [d for m in MODULES[:3] for d in m["defects"]]
    allt = FIRST_TYPES
    mix_from = len(out)
    for i in range(8):
        add("mix", 6, [basic[(i * 3 + k) % len(basic)] for k in range(3)], 3, 600 + i)
    for i in range(8):
        k = 4 + i % 2
        add("mix", 7, [allt[(i * 5 + j) % len(allt)] for j in range(k)], 3, 700 + i)
    for i in range(6):
        k = 3 + i % 4
        add("mix", 8, [allt[(i * 7 + j * 3) % len(allt)] for j in range(k)], 3, 800 + i)
    mix = out[mix_from:]
    del out[mix_from:]
    for m in MODULES[FIRST_MODULES:]:  # новые модули — новые номера, но перед итоговыми
        module_tasks(m)
    new = [d for m in MODULES[FIRST_MODULES:] for d in m["defects"]]
    late = []
    if new:  # итоговые со всеми типами, в том числе новыми
        every = list(REGISTRY)
        start = len(out)
        for i in range(6):
            types, j = [new[i % len(new)]], 0
            while len(types) < 4 + i % 2:  # 4–5 разных типов, первый — из новых
                t = every[(i * 5 + j * 3) % len(every)]
                j += 1
                if t not in types:
                    types.append(t)
            add("mix", 7, types, 3, 900 + i)
        late = out[start:]
        del out[start:]
    return out + mix + late


def module_title(key):
    for m in MODULES:
        if m["key"] == key:
            return f"{m['title']} ({m['lessons']})"
    return "Итоговые задания: смесь всех типов"


def board(key):
    return next(b for b in BOARDS if b["key"] == key)
