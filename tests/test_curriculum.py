"""Программа заданий не сдвигает старые номера (любой Python 3.8+, KiCad не нужен).

  python tests/test_curriculum.py

Прогресс ученика (progress.json) и «начать заново» привязаны к номеру задания. Если при
добавлении типов ошибок задание 057 станет другим, у ученика «пройденным» окажется не то
задание, а сброс пересоздаст чужое. Поэтому:
  - задания из снимка tests/curriculum_134.json (программа до 2026-12-31) — те же поле в поле;
  - номера уникальны, у каждого типа ошибки из реестра есть задания;
  - в заданиях уровней 6–8 типы не повторяются.
curriculum.py читается как текст: реестр типов берётся из defects.py по декораторам @register,
поэтому pcbnew не нужен.
"""
import json
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def registry():
    src = (ROOT / "praktikum" / "defects.py").read_text(encoding="utf-8")
    return re.findall(r'@register\s*\nclass \w+\(Defect\):\s*\n\s*id = "(\w+)"', src)


def main():
    reg = registry()
    src = (ROOT / "praktikum" / "curriculum.py").read_text(encoding="utf-8")
    src = src.replace("from .defects import REGISTRY", f"REGISTRY = dict.fromkeys({reg!r})")
    mod = types.ModuleType("curriculum")
    exec(compile(src, "curriculum.py", "exec"), mod.__dict__)
    prog = mod.build()
    old = json.loads((ROOT / "tests" / "curriculum_134.json").read_text(encoding="utf-8"))
    by_id = {x["id"]: x for x in prog}
    errors = []
    for o in old:
        if by_id.get(o["id"]) != o:
            errors.append(f"задание {o['id']} изменилось: было {o['defects']} ({o['module']}, уровень {o['level']}), "
                          f"стало {by_id.get(o['id'], {}).get('defects')}")
    ids = [x["id"] for x in prog]
    if len(set(ids)) != len(ids):
        errors.append("номера заданий повторяются")
    used = {d for x in prog for d in x["defects"]}
    for d in reg:
        if d not in used:
            errors.append(f"тип ошибки {d} не встречается ни в одном задании")
    for x in prog:
        if x["level"] >= 6 and len(set(x["defects"])) != len(x["defects"]):
            errors.append(f"задание {x['id']}: типы ошибок повторяются {x['defects']}")
    if errors:
        print("ПРОГРАММА ЗАДАНИЙ: НАРУШЕНИЯ")
        for e in errors[:20]:
            print("  -", e)
        return 1
    print(f"программа заданий в порядке: {len(prog)} заданий, {len(reg)} типов ошибок, "
          f"старые {len(old)} без изменений")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
