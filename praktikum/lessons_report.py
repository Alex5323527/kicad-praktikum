"""Отчёт автопроверки уроков (HTML) и текст «что делать» для окна задания. Без pcbnew."""
import html
from pathlib import Path

from . import lessons
from .paths import workspace
from .progress import load_progress
from .style import CSS

MARK = {True: "✓", False: "✗", None: "…"}
EXTRA = """.L{border:1px solid var(--line);border-radius:8px;margin:14px 0;padding:4px 16px 10px}
.L.ok{border-left:5px solid var(--ok)}.L.cur{border-left:5px solid var(--cu)}
.L h2{font-size:20px;margin:10px 0 6px}.t{margin:6px 0 2px;font-weight:600}
.c{margin:3px 0 3px 4px}.c .how{color:var(--mut);margin-left:22px;font-size:15px}
.ok-t{color:var(--ok)}.bad-t{color:var(--bad)}.wait-t{color:var(--mut)}
details summary{cursor:pointer;color:var(--mut)}"""


def _check_html(c, show_how):
    cls = {True: "ok-t", False: "bad-t", None: "wait-t"}[c["ok"]]
    how = f'<div class="how">Как: {html.escape(c["how"])}</div>' if show_how and c["ok"] is not True else ""
    return (f'<div class="c"><span class="{cls}">{MARK[c["ok"]]}</span> <b>{html.escape(c["text"])}</b> — '
            f'{html.escape(c["detail"])}{how}</div>')


def heading(L):
    """«Урок 9. Земля…» или «Проект 2. USB-C…» (у проектов номер уже в названии)."""
    return L["title"] if L["lesson"].startswith("П") else f"Урок {L['lesson']}. {L['title']}"


def render(res):
    cur = res["current"]
    blocks = []
    for L in res["lessons"]:
        is_cur = L["lesson"] == cur
        cls = "ok" if L["passed"] or L.get("earlier") else ("cur" if is_cur else "")
        state = "зачтён ✓" if L["passed"] else "зачтён ранее ✓" if L.get("earlier") else             ("вы здесь" if is_cur else ("начат" if L["started"] else "впереди"))
        inner = []
        for t in L["tasks"]:
            opt = "" if t["required"] else " (дополнительно)"
            inner.append(f'<div class="t">Задание {t["key"]}. {html.escape(t["title"])}{opt}</div>')
            inner += [_check_html(c, is_cur or not t["required"]) for c in t["checks"]]
        if L["manual"]:
            inner.append('<div class="t">Проверьте сами (по файлам это не проверить)</div><ul>' +
                         "".join(f"<li>{html.escape(m)}</li>" for m in L["manual"]) + "</ul>")
        body = "".join(inner)
        if (L["passed"] or L.get("earlier")) and not is_cur:
            body = f"<details><summary>подробности</summary>{body}</details>"
        blocks.append(f'<section class="L {cls}"><h2>{html.escape(heading(L))} — '
                      f'{state}</h2>{body}</section>')
    if res["passed"]:
        verdict = '<p class="verdict pass">Все уроки этого проекта зачтены ✓</p>'
    else:
        cur_l = next((L for L in res["lessons"] if L["lesson"] == cur), None)
        name = heading(cur_l).split(".")[0] if cur_l else "все уроки зачтены ранее"
        verdict = f'<p class="verdict fail">Сейчас: {html.escape(name)}. Исправьте пункты с ✗ и нажмите «Практикум: проверить» снова.</p>'
    page = f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Уроки: {html.escape(res['project'])}</title>
<style>{CSS}{EXTRA}</style></head>
<body><header><h1>Практикум KiCad 10 · проверка уроков</h1>
<p>Проект {html.escape(res['project'])} · {html.escape(res['path'])}</p></header>
<main>{verdict}{''.join(blocks)}
<p class="mut">✓ — выполнено, ✗ — нет, … — пока нельзя проверить (например, платы ещё нет).
Проверяется результат в файлах: схема берётся с диска — сохраните её (Ctrl+S) перед проверкой.</p>
</main></body></html>"""
    out = workspace() / "reports" / f"urok-{res['project']}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out


def task_text(board_path):
    """Текст окна задания для проекта урока: что требуется в текущем уроке (по прогрессу)."""
    ls = lessons.lessons_for(board_path)
    if not ls:
        return None
    done = load_progress().get("lessons") or {}
    cur = next((L for L in ls if not (done.get(lessons.lesson_key(L)) or {}).get("passed")), None)
    name = Path(board_path).stem
    if cur is None:
        return f"Проект {name}: все уроки зачтены ✓\n\nНажмите «Практикум: проверить», чтобы проверить ещё раз."
    lines = [heading(cur), f"Проект {name}", ""]
    for t in cur["tasks"]:
        lines.append(f"Задание {t['key']}. {t['title']}" + ("" if t["required"] else " (дополнительно)"))
        lines += [f"  • {c['text']}" for c in t["checks"]]
        lines.append("")
    if cur.get("manual"):
        lines.append("Проверьте сами:")
        lines += [f"  • {m}" for m in cur["manual"]]
        lines.append("")
    lines += ["Сохраните схему и нажмите «Практикум: проверить».",
              "Не получается — «Практикум: подсказка»: что не так и как исправить."]
    return "\n".join(lines)
