#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Собрать веб-страницу курса из Markdown-файлов этой папки.

  python -m pip install --user markdown     # один раз
  python build_html.py                      # -> kurs/Курс KiCad 10.html

Страница одна, самодостаточная (шрифты — Google Fonts, без интернета — системные;
чек-листы и методика из kurs/src встроены разделами «Материалы»): карта курса в виде
трассы на плате, навигация по урокам (#lesson-N, #project-N), отметки
«пройдено» в localStorage браузера. Источник истины — *.md; страницу не
править руками, а пересобирать.
"""
import html
import json
import os
import posixpath
import re
import sys

# Пакет markdown (BSD) лежит в kurs/src/_vendor, чтобы курс собирался без интернета
# и без установки пакетов. Если там его нет — берётся установленный.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_vendor"))
import markdown  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# Страница курса кладётся прямо в папку kurs/ проекта практикума (с 25.12.2026 исходники
# курса живут в этом же репозитории: kurs/src/06_course, материалы — kurs/src/0*_*).
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "Курс KiCad 10.html"))

PARTS = [
    ("part0_start.md", "Часть 0. С азов"),
    ("part1_basics.md", "Часть 1. Инструмент"),
    ("part2_engineering.md", "Часть 2. Инженерия"),
    ("part3_advanced.md", "Часть 3. Сложные платы"),
    ("part4_kicad.md", "Часть 4. KiCad в глубину"),
    ("part5_fab.md", "Часть 5. От файлов к живой плате"),
]
# материалы базы знаний, на которые ссылаются уроки: встраиваются в страницу
MATERIALS = [
    ("05_review/CHECKLIST.md", "m-checklist", "Контрольный список ревью разводки"),
    ("05_review/README.md", "m-review", "Проверка, когда проверяющий не эксперт"),
    ("05_review/REVIEWER_PROMPT.md", "m-reviewer", "Промпт независимого ИИ-проверяющего"),
    ("01_methodology/01_placement.md", "m-placement", "Методика: расстановка"),
    ("01_methodology/02_power_and_ground.md", "m-power", "Методика: питание и земля"),
    ("01_methodology/03_signal_routing.md", "m-signal", "Методика: сигнальные цепи"),
    ("01_methodology/04_rules_dfm.md", "m-rules", "Методика: правила и технологичность"),
    ("02_sources_and_courses.md", "m-sources", "Источники базы знаний"),
    ("04_prompt/constraint_spec.template.yaml", "m-spec", "Шаблон спецификации платы (constraint_spec.yaml)"),
    ("04_prompt/PCB_AUTOLAYOUT_PROMPT.md", "m-prompt", "Промпт ИИ-разводки с контрольными этапами"),
]
ANCHORS = {"06_course/part0_start.md": "lesson-0-1", "06_course/part4_kicad.md": "lesson-21", "06_course/part5_fab.md": "lesson-33", "06_course/part1_basics.md": "lesson-1", "06_course/part2_engineering.md": "lesson-9",
           "06_course/part3_advanced.md": "lesson-15", "06_course/cheatsheet.md": "cheatsheet",
           "06_course/sources.md": "sources", "06_course/sources_diff.md": "sources-diff", "06_course/books.md": "books", "06_course/kicad8_to_10.md": "kicad8to10", "06_course/README.md": "about", "06_course/glossary.md": "glossary",
           **{f: sid for f, sid, _ in MATERIALS}}


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


SECTION_RE = re.compile(r"^## (Урок|Проект) ([\d.]+?)\. (.+)$", re.M)


LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s")


def loosen_lists(text):
    """Python-Markdown требует пустую строку перед списком/таблицей (GitHub — нет)."""
    out, fence, prev = [], False, ""
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        starts_block = LIST_RE.match(line) or line.lstrip().startswith("|")
        prev_block = LIST_RE.match(prev) or prev.lstrip().startswith("|") or prev.startswith(" ")
        if not fence and starts_block and prev.strip() and not prev_block:
            out.append("")
        out.append(line)
        prev = line if not fence else ""
    return "\n".join(out)


IMG_DIR = os.path.join(HERE, "img")
# img/файл — из уроков; ../06_course/img/файл — из материалов в соседних папках
IMG_RE = re.compile(r'<p><img alt="([^"]*)" src="(?:\.\./06_course/)?img/([\w.-]+)"\s*/?></p>')
FOLD_RE = re.compile(r"<p>\[\[свернуть:\s*(.+?)\]\]</p>(.*?)<p>\[\[/свернуть\]\]</p>", re.S)


def embed_images(h):
    """Абзац ![подпись](img/файл.jpg) -> рисунок с подписью. Картинка встраивается в страницу
    (data URI), чтобы курс оставался одним файлом; щелчок по ней открывает её крупно (скрипт
    в site_template.html). Откуда взяты снимки — img/README.md. Рисунки img/sch_*.svg
    (схемы вместо псевдографики) рисует schemes/gen.py; они вставляются в страницу как <svg>.

    Один и тот же снимок можно поставить в несколько уроков: данные встраиваются только при
    первом появлении (data-shot), а повторные рисунки получают ссылку data-shot-ref, и скрипт
    страницы подставляет картинку при загрузке — страница не растёт."""
    import base64

    def repl(m):
        alt, name = m.group(1), m.group(2)
        path = os.path.join(IMG_DIR, name)
        if not os.path.isfile(path):
            raise SystemExit(f"нет картинки {path}")
        tail = f'alt="{alt}" title="Щёлкните, чтобы увеличить"><figcaption>{alt}</figcaption></figure>'
        if name.endswith(".svg"):
            # рисунок-схема (schemes/gen.py) встраивается как есть: цвета следуют теме страницы
            svg = open(path, encoding="utf-8").read().strip()
            return (f'<figure class="scheme" title="Щёлкните, чтобы увеличить">{svg}'
                    f'<figcaption>{alt}</figcaption></figure>')
        if name in EMBEDDED:
            return f'<figure class="shot"><img data-shot-ref="{name}" {tail}'
        EMBEDDED.add(name)
        mime = "image/png" if name.endswith(".png") else "image/jpeg"
        data = base64.b64encode(open(path, "rb").read()).decode("ascii")
        return f'<figure class="shot"><img data-shot="{name}" src="data:{mime};base64,{data}" {tail}'
    return IMG_RE.sub(repl, h)


EMBEDDED = set()  # снимки, уже встроенные в страницу при этой сборке


def fold_blocks(h):
    """Абзацы [[свернуть: Заголовок]] … [[/свернуть]] -> сворачиваемый блок."""
    return FOLD_RE.sub(lambda m: f'<details class="fold"><summary>{m.group(1)}</summary>{m.group(2)}</details>', h)


def md_to_html(text):
    h = markdown.markdown(loosen_lists(text), extensions=["tables", "fenced_code", "sane_lists"])
    return fold_blocks(embed_images(h))


def fix_links(h, src="06_course"):
    """Ссылки внутри курса -> якоря; на файлы вне страницы -> текст пути."""
    def repl(m):
        href, label = m.group(1), m.group(2)
        if href.startswith(("http://", "https://")):
            return f'<a href="{href}" target="_blank" rel="noopener">{label}</a>'
        path = posixpath.normpath(posixpath.join(src, href.split("#")[0]))
        if path in ANCHORS:
            return f'<a href="#{ANCHORS[path]}">{label}</a>'
        if path == "06_course/site/index.html":
            return f'<span class="path">{label}</span>'
        return f'<span class="path" title="Файл проекта (в страницу не входит): {html.escape(path)}">{label}</span>'
    return re.sub(r'<a href="([^"]+)">(.*?)</a>', repl, h)


# ---------------------------- словарь (glossary.md) ----------------------------
GLOSSARY_FILE = "glossary.md"


def load_glossary():
    """Статьи словаря: группа, слово, расшифровка (первый абзац), варианты, тело."""
    text = read(os.path.join(HERE, GLOSSARY_FILE))
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    entries, group = [], ""
    for block in re.split(r"^(?=##+ )", text, flags=re.M):
        m = re.match(r"^(#+) (.+)\n", block)
        if not m:
            continue
        level, title = len(m.group(1)), m.group(2).strip()
        body = block[m.end():].strip()
        if level == 2:
            group = title
            continue
        if level != 3:
            continue
        variants = []
        vm = re.search(r"^Варианты:\s*(.+)$", body, flags=re.M)
        if vm:
            variants = [v.strip() for v in vm.group(1).split(",") if v.strip()]
            body = (body[:vm.start()] + body[vm.end():]).strip()
        paras = re.split(r"\n\s*\n", body, maxsplit=1)
        short = " ".join(paras[0].split())
        rest = paras[1].strip() if len(paras) > 1 else ""
        entries.append({"group": group, "term": title, "short": short, "variants": variants,
                        "rest": rest, "abbr": "Сокращения" in group})
    return entries


def slug(term):
    return "g-" + re.sub(r"[^0-9a-zа-яё]+", "-", term.lower()).strip("-")


def term_pattern(entries):
    """Одно регулярное выражение на все сокращения: длинные раньше коротких."""
    keys = {}
    for e in entries:
        if e["abbr"]:
            for k in [e["term"]] + e["variants"]:
                keys[k] = e
    order = sorted(keys, key=len, reverse=True)
    alt = "|".join(re.escape(k) for k in order)
    return re.compile(r"(?<![0-9A-Za-zА-Яа-яЁё_])(" + alt + r")(?![0-9A-Za-zА-Яа-яЁё_])"), keys


SKIP_TAGS = {"code", "pre", "a", "abbr", "h1", "h2", "h3", "h4", "summary", "script", "style", "svg"}


def annotate(h, pat, keys, found=None):
    """Обернуть сокращения в тексте (не в коде, ссылках, заголовках) в <abbr title=...>."""
    out, stack = [], []
    for part in re.split(r"(<[^>]+>)", h):
        if part.startswith("<"):
            m = re.match(r"<(/?)([a-zA-Z0-9]+)", part)
            if m:
                tag = m.group(2).lower()
                if tag in SKIP_TAGS and not part.endswith("/>"):
                    if m.group(1):
                        if tag in stack:
                            while stack and stack.pop() != tag:
                                pass
                    else:
                        stack.append(tag)
            out.append(part)
            continue
        if stack or not part:
            out.append(part)
            continue

        def repl(mm):
            e = keys[mm.group(1)]
            if found is not None and e["term"] not in found:
                found.append(e["term"])
            return f'<abbr title="{html.escape(e["short"], quote=True)}">{mm.group(1)}</abbr>'
        out.append(pat.sub(repl, part))
    return "".join(out)


def abbr_box(found, by_term):
    if not found:
        return ""
    items = "".join(
        f'<dt>{html.escape(t)}</dt><dd>{html.escape(by_term[t]["short"])}</dd>' for t in found)
    names = ", ".join(html.escape(t) for t in found)
    return (f'<details class="abbr-box"><summary>Сокращения в этом уроке: {names}</summary>'
            f'<dl>{items}</dl><p class="abbr-more">Подробные объяснения — в '
            f'<a href="#glossary">словаре терминов и сокращений</a>.</p></details>')


def collapse_answers(h):
    """Абзац «Ответы.» и всё после него до следующего заголовка — в свёрнутый блок."""
    def repl(m):
        inner = re.sub(r"^<p><strong>Ответы?\.</strong>\s*", "<p>", m.group(1))
        return ('<details class="answers"><summary>Показать ответы — сначала ответьте сами'
                '</summary>' + inner + '</details>')
    return re.sub(r"(<p><strong>Ответы?\.</strong>.*?)(?=<h[23]|$)", repl, h, flags=re.S)


def glossary_section(entries):
    intro = read(os.path.join(HERE, GLOSSARY_FILE))
    intro = re.sub(r"<!--.*?-->", "", intro, flags=re.S)
    intro = intro.split("\n## ", 1)[0]
    intro = re.sub(r"^# .+\n", "", intro, count=1)
    parts = [md_to_html(intro),
             '<p class="gl-tools"><input type="search" id="gl-find" placeholder="Найти слово…" '
             'aria-label="Найти слово в словаре"> <button type="button" id="gl-open">Развернуть все</button> '
             '<button type="button" id="gl-close">Свернуть все</button></p>']
    group = None
    for e in entries:
        if e["group"] != group:
            group = e["group"]
            parts.append(f"<h3>{html.escape(group)}</h3>")
        body = md_to_html(e["rest"]) if e["rest"] else ""
        parts.append(f'<details class="term" id="{slug(e["term"])}"><summary><b>{html.escape(e["term"])}</b>'
                     f' — {html.escape(e["short"])}</summary>{body}</details>')
    return {"id": "glossary", "kind": "ref", "num": 0, "title": "Словарь терминов и сокращений",
            "part": "Начало", "html": "".join(parts)}


def split_part(fname, part_title):
    text = read(os.path.join(HERE, fname))
    intro_end = SECTION_RE.search(text).start()
    marks = list(SECTION_RE.finditer(text))
    out = []
    for i, m in enumerate(marks):
        body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        body = re.sub(r"\n---\s*$", "\n", body.strip())
        kind = "lesson" if m.group(1) == "Урок" else "project"
        out.append({
            "id": f"{kind}-{m.group(2)}".replace(".", "-"), "kind": kind, "num": m.group(2),
            "title": m.group(3).strip(), "part": part_title,
            "html": fix_links(md_to_html(body)),
        })
    return text[:intro_end], out


def whole(fname, sid, title, part="Справка", src="06_course"):
    text = read(os.path.join(HERE, fname))
    if fname.endswith((".yaml", ".yml")):  # шаблон — целиком, как файл: скопировать и заполнить
        text = ("Скопируйте текст ниже в файл `constraint_spec.yaml` своего проекта и заполните.\n\n"
                "```yaml\n" + text.rstrip() + "\n```\n")
    text = re.sub(r"^# .+\n", "", text, count=1)
    return {"id": sid, "kind": "ref", "num": 0, "title": title, "part": part,
            "html": fix_links(md_to_html(text), src)}


def main():
    sections = [whole("README.md", "about", "О курсе")]
    sections[0]["part"] = "Начало"
    for fname, title in PARTS:
        _, secs = split_part(fname, title)
        sections += secs
    sections += [whole("cheatsheet.md", "cheatsheet", "Шпаргалка"),
                 whole("books.md", "books", "Лучшие книги и учебники"),
                 whole("kicad8_to_10.md", "kicad8to10", "KiCad 8 → 10: замены к книгам"),
                 whole("sources_diff.md", "sources-diff", "Где источники расходятся"),
                 whole("sources.md", "sources", "Источники"),
                 whole("COVERAGE.md", "coverage", "Полнота курса")]
    note = ('<p class="note"><em>Справочный материал для тех, кто уже прошёл уроки 9–19: рабочая '
            'методика, по которой составлен курс. Примеры взяты из реального проекта автора — плат '
            'магнитофона «Олимп-005С» (силовая плата BRD-DRV с напряжением до 130 В, плата управления '
            'BRD-CTRL, звуковая плата BRD-AUDIO). Проверки check_layout_constraints и measure_loop_area '
            'есть только в доработанной автором версии MCP-сервера KiCad (программы, через которую '
            'ИИ-помощник работает с платой); в общедоступной версии их нет. Переносите в свои платы '
            'порядок работы и правила, а не числа.</em></p>')
    for f, sid, title in MATERIALS:
        sec = whole(os.path.join("..", f), sid, title, "Материалы", posixpath.dirname(f))
        sec["html"] = note + sec["html"]
        sections.append(sec)
    entries = load_glossary()
    by_term = {e["term"]: e for e in entries}
    pat, keys = term_pattern(entries)
    for sec in sections:
        found = []
        sec["html"] = annotate(collapse_answers(sec["html"]), pat, keys, found)
        if sec["kind"] in ("lesson", "project"):
            sec["html"] = abbr_box(found, by_term) + sec["html"]
    sections.insert(1, glossary_section(entries))
    meta = [{k: s[k] for k in ("id", "kind", "num", "title", "part")} for s in sections]
    arts = "\n".join(
        f'<article id="{s["id"]}" class="sec" data-kind="{s["kind"]}">'
        f'<p class="crumb">{html.escape(s["part"])}</p>'
        f'<h2>{"Урок " + str(s["num"]) + ". " if s["kind"] == "lesson" else "Проект " + str(s["num"]) + ". " if s["kind"] == "project" else ""}'
        f'{html.escape(s["title"])}</h2>{s["html"]}</article>'
        for s in sections)
    tpl = read(os.path.join(HERE, "site_template.html"))
    meta_js = json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")
    page = tpl.replace("/*META*/[]", meta_js).replace("<!--ARTICLES-->", arts)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)
    print(f"{OUT}: {len(sections)} разделов, {len(page) // 1024} КБ")


if __name__ == "__main__":
    main()
