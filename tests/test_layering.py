"""Граница с pcbnew (любой Python 3.8+, KiCad не нужен): python tests/test_layering.py

pcbnew в KiCad 11 уходит, поэтому в ядре практикума (praktikum/) с ним работает только
переходник praktikum/kicad.py. Тест проверяет по тексту программ (без запуска):
  1. pcbnew импортирует только kicad.py;
  2. методы объектов платы в стиле pcbnew (с заглавной буквы: GetNetname, SetWidth…), которые
     вызывает ядро, все перечислены в kicad.PROTOCOL — это объём переделки при переходе
     на KiCad 11, и он не должен расти незаметно;
  3. в PROTOCOL нет методов, которые уже никто не вызывает (список остаётся точным).
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "praktikum"


def protocol():
    tree = ast.parse((CORE / "kicad.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PROTOCOL":
            call = node.value  # frozenset("""…""".split())
            return set(call.args[0].func.value.value.split())
    raise SystemExit("в kicad.py нет PROTOCOL")


def main():
    errors = []
    proto = protocol()
    used = set()
    for f in sorted(CORE.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        # вызовы через импортированные модули (zipfile.ZipFile, random.Random, ctypes…) —
        # стандартная библиотека, а не объекты платы
        modules = {a.asname or a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)
                   for a in n.names}

        def root(x):
            while isinstance(x, ast.Attribute):
                x = x.value
            return x.id if isinstance(x, ast.Name) else None

        for node in ast.walk(tree):
            if (f.name != "kicad.py" and isinstance(node, ast.Attribute) and node.attr.startswith("m_")
                    and isinstance(node.ctx, ast.Load)):
                used.add(node.attr)
                if node.attr not in proto:
                    errors.append(f"{f.name}:{node.lineno}: поле {node.attr} не записано в kicad.PROTOCOL")
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            if any(m.split(".")[0] == "pcbnew" for m in mods) and f.name != "kicad.py":
                errors.append(f"{f.name}:{node.lineno}: импорт pcbnew мимо переходника kicad.py")
            if (f.name != "kicad.py" and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and re.match(r"[A-Z]", node.func.attr)):
                owner = node.func.value
                if root(owner) in modules | {"kicad"}:
                    continue  # функция переходника или стандартной библиотеки, а не метод объекта платы
                used.add(node.func.attr)
                if node.func.attr not in proto:
                    errors.append(f"{f.name}:{node.lineno}: метод {node.func.attr}() не записан в kicad.PROTOCOL")
    for name in sorted(proto - used):
        errors.append(f"kicad.PROTOCOL: метод {name} никто не вызывает — уберите его из списка")
    if errors:
        print("ГРАНИЦА С PCBNEW: НАРУШЕНИЯ")
        for e in errors:
            print("  -", e)
        return 1
    print(f"граница с pcbnew в порядке: импорт только в kicad.py, методов объектов платы {len(used)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
