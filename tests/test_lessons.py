"""Самопроверка автопроверки уроков (Python из KiCad 10: генератору нужен pcbnew).

  python tests/test_lessons.py

Строит эталонные проекты уроков и варианты с заложенными ошибками (tests/lesson_fixtures.py)
и сверяет: правильный проект засчитан, у неправильного не засчитан именно нужный урок
и провален именно нужный критерий. Каждый проект строится в отдельном процессе (pcbnew).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PRAKTIKUM_WORKSPACE", tempfile.mkdtemp(prefix="praktikum_ws_"))
# урок 21 пишет шаблон в папку шаблонов KiCad: в тесте — во временную, настоящую не трогаем
os.environ["KICAD_USER_TEMPLATE_DIR"] = tempfile.mkdtemp(prefix="praktikum_tpl_")
from praktikum import lessons  # noqa: E402

# (проект, вариант, {урок: зачтён?}, [(урок, начало текста критерия, ожидаемый ok)])
CASES = [
    ("urok-0-4", "ok", {"0.4": True}, [("0.4", "R1 = 470 Ом в схеме", False)]),
    ("urok-0-4", "thin", {"0.4": False}, [("0.4", "Дорожки не тоньше", False)]),
    ("urok-0-4", "nozone", {"0.4": False}, [("0.4", "Полигон GND", False)]),
    ("urok-0-4", "open", {"0.4": False}, [("0.4", "Неразведённых", False)]),
    ("urok-0-4", "b", {"0.4": True}, [("0.4", "Два крепёжных", True), ("0.4", "R1 = 470 Ом на плате", True)]),
    ("blinky555", "ok", {**{k: True for k in "2345678"}, "9": False, "10": True, "20": False, **{k: False for k in ['21', '28', '29', '30', '32', '33', '35', '39']}},
     [("9", "Каждая дорожка на B.Cu", False)]),
    ("blinky555", "sch", {"2": True, "3": True, "4": False}, [("5", "C3", None)]),
    ("blinky555", "farcap", {"4": True, "5": False, "6": True, "10": False}, [("5", "C3", False)]),
    ("blinky555", "cut", {"5": True, "7": False, "9": False}, [("7", "Земля на B.Cu одним куском", False)]),
    ("blinky555", "l9", {"8": True, "9": True}, []),
    ("blinky555", "l20", {"20": True}, []),
    # часть 2: уроки 9–14, проекты 2–4
    ("blinky555-smd", "ok", {"11": True, "34": True}, []),
    ("blinky555-smd", "nobom", {"11": False, "34": False}, [("11", "Перечень деталей", False), ("11", "Файл координат", True)]),
    ("pic", "plain", {"6": True, "9": False, "13": False},
     [("9", "Кусков земли", False), ("13", "Правило vcc_pic", False)]),
    ("pic", "l13", {"13": True}, [("13", "DRC находит", True)]),
    ("usb3v3", "ok", {}, [("П2", "Схема как", True), ("П2", "C1 и C2", True), ("П2", "Не меньше 4", True),
                          ("П2", "На шелкографии", True), ("П2", "Земля на B.Cu", True)]),
    ("usb3v3", "far", {}, [("П2", "C1 и C2", False), ("П2", "Не меньше 4", False), ("П2", "На шелкографии", False)]),
    ("usb3v3", "onecc", {}, [("П2", "Схема как", False)]),
    ("buck5v", "ok", {"14": True, "19": True, "37": True}, [("П4", "Схема по техническому описанию", True), ("П4", "Силовые", True),
                                    ("П4", "Тепловые", True), ("П4", "Контрольные", True)]),
    ("buck5v", "bad", {"14": False, "19": False, "37": False}, [("14", "Входной", False), ("14", "Дорожка FB", False),
                                      ("14", "VIN, VOUT", False), ("П4", "Силовые", False)]),
    ("stm32min", "ok", {"22": False, "26": False, "36": False}, [("12", "Питание", True), ("12", "Развязка", True), ("12", "NRST", True),
                            ("12", "Разъём SWD", True), ("12", "Светодиод", True), ("12", "Каждый 100", True),
                            ("П3", "USB-пара", True), ("П3", "Контрольные", True)]),
    ("stm32min", "bad", {"12": False}, [("12", "Развязка", False), ("12", "NRST", False), ("12", "Каждый 100", False),
                                        ("П3", "USB-пара", False)]),
    # часть 3: уроки 15–20, проекты 5–7
    ("stm32min", "4l", {"16": True}, [("15", "Стек", True), ("15", "L2 — земля", True), ("15", "L2 без", True),
                                      ("15", "У каждого", True)]),
    ("stm32min", "4lbad", {"15": False, "16": False},
     [("15", "Стек", False), ("15", "L2 — земля", False), ("15", "У каждого", False), ("16", "Цепи USB", False),
      ("16", "Пара на F.Cu", False)]),
    ("adc16", "ok", {"17": True}, [("П5", "Схема проекта 5", True), ("П5", "Входные", True), ("П5", "100 нФ", True)]),
    ("adc16", "bad", {"17": False}, [("17", "Дорожки I²C", False), ("17", "ADS1115", False), ("17", "Переход земли", False),
                                     ("П5", "Входные", False), ("П5", "100 нФ", False)]),
    ("halfbridge", "ok", {"18": True, "П7": True}, [("П6", "Схема проекта 6", True), ("П6", "Драйвер", True),
                                                    ("П6", "Силовые", True), ("П6", "Контрольные", True)]),
    ("halfbridge", "bad", {"18": False, "П7": False}, [("18", "Отводы", False), ("18", "INA181", False),
                                                       ("П6", "Драйвер", False), ("П6", "Класс HV", False)]),
    # части 4–5: уроки 21–39
    ("blinky555-l4", "ok", {k: True for k in ["21", "25", "28", "29", "30", "32", "33", "35", "39"]}, []),
    ("stm32min-l26", "ok", {"26": True, "36": True}, []),
    ("stm32min-l22", "ok", {}, [("22", "Листы", True), ("22", "Один лист", True), ("22", "Шина", True)]),
    ("stm32min-l22", "bad", {}, [("22", "Один лист", False)]),
    ("pcm1808", "ok", {"23": True, "24": True}, []),
    ("pcm1808", "bad", {"23": False, "24": False}, [("23", "PCM1808-Q1", False), ("24", "Посадочное место", False),
                                                    ("24", "STEP", False)]),
    ("rcfilter", "ok", {"25": True}, []),
    ("rcfilter", "bad", {"25": False}, []),
    ("multichannel", "ok", {}, [("27", "Четыре канала", True)]),
    ("multichannel", "plain", {}, [("27", "Четыре канала", False)]),
]


def build(project, variant, dest):
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "lesson_fixtures.py"), project, str(dest), variant],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = [ln for ln in r.stdout.splitlines() if ln.strip()]
    if r.returncode or not out:
        raise RuntimeError(f"не построен {project}/{variant}: {r.stderr[-400:]}")
    return Path(out[-1]).with_suffix(".kicad_pcb")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="praktikum_lessons_"))
    fails = 0
    for project, variant, want, crit in CASES:
        pcb = build(project, variant, tmp / f"{project}_{variant}")
        res = lessons.check(pcb, record=False)
        if not res.get("ok"):
            print(f"СБОЙ {project}/{variant}: {res.get('error')}")
            fails += 1
            continue
        got = {L["lesson"]: L for L in res["lessons"]}
        errs = [f"урок {k}: зачтён={got[k]['passed']}, ждали {v}" for k, v in want.items() if got[k]["passed"] != v]
        for les, start, ok in crit:
            c = next((c for t in got[les]["tasks"] for c in t["checks"] if c["text"].startswith(start)), None)
            if c is None or c["ok"] != ok:
                errs.append(f"урок {les} «{start}»: {c and c['ok']} ({c and c['detail']}), ждали {ok}")
        print(("OK  " if not errs else "СБОЙ") + f" {project}/{variant}" + ("" if not errs else ": " + "; ".join(errs)))
        fails += bool(errs)
    print("ВСЕ ПРОВЕРКИ УРОКОВ ПРОШЛИ" if not fails else f"сбоев: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
