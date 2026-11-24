"""Кнопка «Практикум: подсказка» — следующая ступень подсказки; на 2-й ступени выделяет место на плате."""
from praktikum_common import Cancelled, run, board_path, core, kicad_board, save, say, select_refs, show


def main():
    _, board = kicad_board()
    save(board)
    res = core("hint", board_path(board))
    if not res.get("ok"):
        say("Практикум: " + res.get("error", "ошибка"))
        show("Практикум", res.get("error", "ошибка"), ok=False)
        return
    if res.get("text"):
        say("Практикум: " + res["text"])
        show("Практикум: подсказка", res["text"])
        return
    loc = res.get("select") or {}
    try:
        n = select_refs(board, loc.get("refs"))
    except Cancelled:
        n = 0
    text = f"Ошибка {res['defect_no']}, подсказка {res['level']} из 3:\n\n" + "\n\n".join(
        f"{k}. {t}" for k, t in enumerate(res["texts"], 1))
    if n:
        text += "\n\nНужные детали выделены на плате."
    elif loc.get("pos"):
        text += f"\n\nСмотрите около точки X={loc['pos'][0]}, Y={loc['pos'][1]} мм (координаты курсора — внизу окна KiCad)."
    say("Практикум: подсказка " + str(res["level"]) + "/3")
    show("Практикум: подсказка", text, res.get("report"))

if __name__ == "__main__":
    run(main)
