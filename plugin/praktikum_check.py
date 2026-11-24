"""Кнопка «Практикум: проверить» — сохранить плату, проверить задание, открыть отчёт."""
from praktikum_common import board_path, core, kicad_board, open_report, say


def main():
    _, board = kicad_board()
    board.save()
    res = core("check", board_path(board))
    if not res.get("ok"):
        say("Практикум: " + res.get("error", "ошибка проверки"))
        return
    fixed = sum(d["fixed"] for d in res["defects"])
    total = len(res["defects"])
    if res["passed"]:
        say(f"Практикум, задание {res['id']}: выполнено ✓. Дальше — «Практикум: следующее задание».")
    elif res["level"] == 8:
        say(f"Практикум, задание {res['id']}: исправлены не все ошибки. Подробности — в отчёте.")
    else:
        say(f"Практикум, задание {res['id']}: исправлено {fixed} из {total}. Подробности — в отчёте.")
    open_report(res)


if __name__ == "__main__":
    main()
