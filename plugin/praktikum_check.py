"""Кнопка «Практикум: проверить» — проверить текущее содержимое платы и показать итог."""
from praktikum_common import core_on_board, kicad_board, run, say, show


def main():
    _, board = kicad_board()
    res, saved = core_on_board("check", board)
    if not res.get("ok"):
        msg = res.get("error", "ошибка проверки")
        say("Практикум: " + msg)
        show("Практикум", msg, ok=False)
        return
    if res.get("kind") == "lessons":
        return show_lessons(res, saved)
    fixed = sum(d["fixed"] for d in res["defects"])
    total = len(res["defects"])
    hidden = res["level"] in (3, 5, 6, 7, 8)
    lines = []
    for i, d in enumerate(res["defects"], 1):
        if res["level"] == 8 and not d["fixed"]:
            continue
        if d["fixed"] or not hidden:
            lines.append(f"{'✓' if d['fixed'] else '✗'} {i}. {d['title']}: {d['detail']}")
        else:  # тип скрыт уровнем задания — не подсказываем
            lines.append(f"✗ {i}. ошибка не найдена")
    if res.get("new_errors"):
        lines.append("Новые ошибки DRC (их не было в эталоне): " +
                     ", ".join(f"{k} — {v}" for k, v in res["new_errors"].items()))
    if res["passed"]:
        head = f"Задание {res['id']} выполнено ✓\n\nДальше — кнопка «Практикум: следующее задание»."
    elif res["level"] == 8:
        head = f"Задание {res['id']}: исправлены не все ошибки."
    else:
        head = f"Задание {res['id']}: исправлено {fixed} из {total}."
    text = head + ("\n\n" + "\n".join(lines) if lines else "")
    if res["passed"] and not saved:
        text += "\n\nПлата ещё не сохранена: нажмите Ctrl+S в редакторе плат."
    say("Практикум: " + head.splitlines()[0])
    show("Практикум: проверка", text, res.get("report"), ok=res["passed"])


def show_lessons(res, saved):
    """Итог проверки уроков: зачтённые уроки строкой, у текущего — невыполненные пункты."""
    lines = []
    for L in res["lessons"]:
        if L["passed"]:
            lines.append(f"✓ Урок {L['lesson']} зачтён")
            continue
        if L["lesson"] != res["current"]:
            continue
        lines.append(f"Урок {L['lesson']}. {L['title']}:")
        for t in L["tasks"]:
            if not t["required"]:
                continue
            for c in t["checks"]:
                if c["ok"] is not True:
                    lines.append(f"{'✗' if c['ok'] is False else '…'} {c['text']}: {c['detail']}")
    if res["passed"]:
        head = f"Проект {res['project']}: все уроки зачтены ✓"
    else:
        head = f"Проект {res['project']}: текущий урок {res['current']}"
    text = head + "\n\n" + "\n".join(lines) + "\n\nПодробности и «как исправить» — в отчёте."
    if not saved:
        text += "\n\nПлата ещё не сохранена: нажмите Ctrl+S в редакторе плат."
    text += "\nСхема берётся с диска: сохраните её перед проверкой."
    say("Практикум: " + head)
    show("Практикум: проверка уроков", text, res.get("report"), ok=res["passed"])


if __name__ == "__main__":
    run(main)
