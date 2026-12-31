"""Проверка собранной страницы курса (любой Python 3.8+, KiCad не нужен).

  python tests/test_course.py

Сначала соберите страницу: python kurs/src/06_course/build_html.py.
Проверяет то, что глазами легко пропустить:
  - каждая внутренняя ссылка href="#…" ведёт на существующий якорь;
  - у разделов и словарных статей нет повторяющихся id;
  - в тексте не осталось Markdown-картинок ![…](…) и необработанных [[свернуть]];
  - в блоках кода нет псевдографики (рамок из символов) — для схем есть рисунки sch_*.svg;
  - каждый рисунок img/sch_*.svg стоит хотя бы в одном уроке или материале;
  - в рисунках нет всплывающих расшифровок <abbr> (их ставит словарь, внутри <svg> им не место).
Код выхода 1 и список нарушений, если что-то не так.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "kurs" / "Курс KiCad 10.html"
SRC = ROOT / "kurs" / "src"
BOX = re.compile("[┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬]")


def main():
    if not PAGE.exists():
        print(f"нет страницы {PAGE}: сначала соберите курс")
        return 1
    page = PAGE.read_text(encoding="utf-8")
    errors = []

    ids = re.findall(r'\sid="([^"]+)"', page)
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        errors.append("повторяющиеся id: " + ", ".join(dup[:10]))
    idset = set(ids)
    for href in sorted(set(re.findall(r'href="#([^"]+)"', page))):
        if "${" in href:  # шаблонная строка в скрипте страницы, а не ссылка
            continue
        if href not in idset:
            errors.append(f"ссылка #{href} ведёт в никуда")

    body = page.split("<!--ARTICLES-->")[-1] if "<!--ARTICLES-->" in page else page
    if re.search(r"!\[[^\]]*\]\([^)]+\)", body):
        errors.append("в тексте осталась Markdown-картинка ![…](…) — не тот формат строки или нет файла")
    if "[[свернуть" in body or "[[/свернуть" in body:
        errors.append("остался необработанный блок [[свернуть]] — нужен пустой абзац вокруг")

    for m in re.finditer(r"<pre>(.*?)</pre>", page, re.S):
        if BOX.search(m.group(1)):
            first = re.sub(r"<[^>]+>", "", m.group(1)).strip().splitlines()[0][:60]
            errors.append(f"псевдографика в блоке кода: «{first}» — нарисуйте рисунок (schemes/gen.py)")

    used = set()
    for md in (m for m in SRC.rglob("*.md") if m.parent.name != "img"):  # img/README — описание, не урок
        used |= set(re.findall(r"img/(sch_[\w-]+\.svg)", md.read_text(encoding="utf-8")))
    for svg in sorted((SRC / "06_course" / "img").glob("sch_*.svg")):
        if svg.name not in used:
            errors.append(f"рисунок {svg.name} нигде не используется")

    for m in re.finditer(r"<svg\b.*?</svg>", page, re.S):
        if "<abbr" in m.group(0):
            errors.append("расшифровка <abbr> внутри рисунка <svg>")
            break

    if errors:
        print("КУРС: НАРУШЕНИЯ")
        for e in errors:
            print("  -", e)
        return 1
    links = len(set(re.findall(r'href="#([^"]+)"', page)))
    print(f"курс: страница в порядке (id {len(idset)}, внутренних ссылок {links}, рисунков-схем {len(used)})")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
