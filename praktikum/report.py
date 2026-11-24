"""HTML-отчёт о проверке задания (открывается в браузере из плагина)."""
import html
from pathlib import Path

from . import curriculum
from .exercise import fmt, load_progress, task_text
from .defects import REGISTRY
from .paths import workspace

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#0b1310);--ink:light-dark(#14211b,#e3ebe6);--mut:light-dark(#4d5e56,#9fb2a8);
--line:light-dark(#d9e2dd,#24352d);--mask:#0d4a35;--cu:#d4802a;--ok:light-dark(#0a7a4f,#5fd39f);--bad:light-dark(#b3261e,#ff8a80)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.6 "Segoe UI",system-ui,sans-serif}
header{background:var(--mask);color:#f4f7f2;padding:22px max(5vw,16px)}h1{margin:0;font:700 30px/1.15 "Segoe UI",sans-serif}
header p{margin:6px 0 0;color:#cfe2d8}main{max-width:900px;margin:0 auto;padding:22px max(4vw,16px)}
.verdict{font:700 22px/1.3 "Segoe UI",sans-serif;margin:0 0 14px}.pass{color:var(--ok)}.fail{color:var(--bad)}
.d{border:1px solid var(--line);border-left:4px solid var(--cu);border-radius:6px;padding:12px 14px;margin:10px 0}
.d.ok{border-left-color:var(--ok)}.d h3{margin:0 0 4px;font-size:17px}.d p{margin:4px 0}.mut{color:var(--mut)}
pre{white-space:pre-wrap;background:light-dark(#f4f6f2,#0f1a15);border:1px solid var(--line);border-radius:6px;padding:12px}
ul{padding-left:20px}
"""


def render(res, hint_res=None):
    meta = res["meta"]
    e = load_progress()["exercises"].get(meta["id"], {})
    lv = meta["level"]
    hidden = lv in (3, 5, 6, 7, 8)
    fixed = sum(r["fixed"] for r in res["defects"])
    total = len(res["defects"])
    if res["passed"]:
        verdict = f'<p class="verdict pass">Задание выполнено ✓ (попыток: {e.get("attempts", 1)}, подсказок: {e.get("hints", 0)})</p>'
    elif lv == 8:
        verdict = '<p class="verdict fail">Ещё не всё. Найдены и исправлены не все ошибки.</p>'
    else:
        verdict = f'<p class="verdict fail">Исправлено {fixed} из {total}.</p>'
    blocks = []
    for i, r in enumerate(res["defects"]):
        rec = meta["defects"][i]
        d = REGISTRY[r["type"]]
        hl = e.get(f"h{i}", 0)
        reveal = r["fixed"] or not hidden or hl >= 1
        name = html.escape(f"{d.title} (урок {d.lesson})") if reveal else "ошибка не найдена"
        body = [f"<p>{html.escape(r['detail'])}</p>" if reveal else ""]
        if r["fixed"] or hl >= 1:
            body.append(f'<p class="mut">Почему это важно: {html.escape(d.why)}</p>')
        if not r["fixed"] and hl:
            body.append("<ul>" + "".join(f"<li>{html.escape(fmt(d.hints[k], rec))}</li>" for k in range(hl)) + "</ul>")
        if lv == 8 and not r["fixed"]:
            continue
        mark = "✓" if r["fixed"] else "✗"
        blocks.append(f'<div class="d{" ok" if r["fixed"] else ""}"><h3>{mark} Ошибка {i + 1}: {name}</h3>{"".join(body)}</div>')
    extra = ""
    if res["new_errors"]:
        items = "".join(f"<li>{html.escape(x['description'])}: {html.escape('; '.join(x['items']))}</li>"
                        for x in res["new_error_items"])
        extra += (f'<div class="d"><h3>Новые ошибки DRC (их не было в эталоне)</h3>'
                  f'<p>{html.escape(", ".join(f"{k}: {v}" for k, v in res["new_errors"].items()))}</p><ul>{items}</ul></div>')
    if res["unconnected"] > res["ref_unconnected"]:
        extra += f'<div class="d"><h3>Неразведённых соединений: {res["unconnected"]}</h3><p>В эталоне: {res["ref_unconnected"]}.</p></div>'
    task = html.escape(task_text(meta))
    page = f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Практикум {meta['id']}</title><style>{CSS}</style></head>
<body><header><h1>Практикум KiCad 10 · задание {meta['id']}</h1>
<p>{html.escape(curriculum.module_title(meta['module']))} · уровень {lv}: {html.escape(curriculum.LEVELS[lv])}</p></header>
<main>{verdict}{''.join(blocks)}{extra}<h2>Задание</h2><pre>{task}</pre>
<p class="mut">Подсказка: кнопка «Практикум: подсказка» в редакторе плат. Следующее задание — «Практикум: следующее задание».</p>
</main></body></html>"""
    out = workspace() / "reports" / f"{meta['id']}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out


def render_status():
    from .curriculum import build, module_title
    p = load_progress()["exercises"]
    rows = []
    last = None
    for s in build():
        if s["module"] != last:
            rows.append(f'<tr><th colspan="4">{html.escape(module_title(s["module"]))}</th></tr>')
            last = s["module"]
        e = p.get(s["id"], {})
        st = "✓" if e.get("passed") else ("…" if e.get("path") else "")
        types = ", ".join(REGISTRY[d].title for d in s["defects"]) if s["level"] in (1, 2, 4) else f"{len(s['defects'])} ош."
        rows.append(f'<tr><td>{s["id"]}</td><td>{s["level"]}</td><td>{html.escape(types)}</td><td>{st}</td></tr>')
    done = sum(1 for e in p.values() if e.get("passed"))
    page = f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Практикум: прогресс</title><style>{CSS}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}}</style></head>
<body><header><h1>Практикум KiCad 10 · прогресс</h1><p>Пройдено заданий: {done} из {len(build())}</p></header>
<main><table><tr><th>№</th><th>Уровень</th><th>Ошибки</th><th></th></tr>{''.join(rows)}</table></main></body></html>"""
    out = workspace() / "reports" / "progress.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
