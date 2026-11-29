"""Кнопка «Практикум: подсказка» — следующая ступень подсказки; на 2-й ступени выделяет место на плате."""
from praktikum_common import core_on_board, kicad_board, run, say, select_items, show


def main():
    _, board = kicad_board()
    res, _ = core_on_board("hint", board)
    if not res.get("ok"):
        say("Практикум: " + res.get("error", "ошибка"))
        show("Практикум", res.get("error", "ошибка"), ok=False)
        return
    if "lesson" in res or (res.get("texts") and "defect_no" not in res):  # проект урока курса
        say("Практикум: подсказка по уроку")
        show("Практикум: подсказка", "\n\n".join(res["texts"]), res.get("report"))
        return
    if res.get("text"):
        say("Практикум: " + res["text"])
        show("Практикум: подсказка", res["text"])
        return
    loc = res.get("select") or {}
    n = select_items(board, loc.get("uuids"))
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
