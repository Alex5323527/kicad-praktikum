"""Проверка praktikum/rutext.py: числа в сообщениях — с десятичной запятой, имена и версии не трогаются.
Запуск: python tests/test_rutext.py (подходит любой Python 3, KiCad не нужен)."""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("rutext", ROOT / "praktikum" / "rutext.py")
rutext = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rutext)

CASES = [
    ("Дорожки не тоньше 0.4 мм", "Дорожки не тоньше 0,4 мм"),
    ("свой 5.1 кОм на каждый CC", "свой 5,1 кОм на каждый CC"),
    ("ток до 0.25 А", "ток до 0,25 А"),
    ("итог 1.6 ± 0.1 мм", "итог 1,6 ± 0,1 мм"),
    ("площадки 1.5 × 0.45 мм", "площадки 1,5 × 0,45 мм"),
    ("ширина 0.3–0.4 мм", "ширина 0,3–0,4 мм"),
    ("около точки X=178.44, Y=90.17 мм", "около точки X = 178,44; Y = 90,17 мм"),
    ("нагрев на 10.5 °C", "нагрев на 10,5 °C"),
    # не трогать: имена посадочных мест, версии, числа без единиц, имена файлов
    ("MountingHole_3.2mm_M3", "MountingHole_3.2mm_M3"),
    ("KiCad 10.0.8", "KiCad 10.0.8"),
    ("TSSOP-14_4.4x5mm_P0.65mm.step", "TSSOP-14_4.4x5mm_P0.65mm.step"),
    ("версия 2026-12-26.1", "версия 2026-12-26.1"),
    ("файл board.kicad_pcb", "файл board.kicad_pcb"),
]
bad = 0
for src, want in CASES:
    got = rutext.ru(src)
    if got != want:
        bad += 1
        print(f"ОШИБКА: {src!r} -> {got!r}, ожидалось {want!r}")
if bad:
    sys.exit(f"rutext: ошибок {bad} из {len(CASES)}")
print(f"rutext: все {len(CASES)} случаев верны")
