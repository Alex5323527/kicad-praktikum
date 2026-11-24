"""Кнопка «Практикум: подсказка» — следующая ступень подсказки; на 2-й ступени выделяет место на плате."""
from praktikum_common import board_path, core, kicad_board, open_report, say, select_refs


def main():
    _, board = kicad_board()
    board.save()
    res = core("hint", board_path(board))
    if not res.get("ok"):
        say("Практикум: " + res.get("error", "ошибка"))
        return
    if res.get("text"):
        say("Практикум: " + res["text"])
        return
    say(f"Практикум, ошибка {res['defect_no']}, подсказка {res['level']}/3: " + " → ".join(res["texts"]))
    loc = res.get("select") or {}
    n = select_refs(board, loc.get("refs"))
    if not n and loc.get("pos"):
        say(f"Смотрите около точки X={loc['pos'][0]} Y={loc['pos'][1]} мм (координаты внизу окна).")
    open_report(res)


if __name__ == "__main__":
    main()
