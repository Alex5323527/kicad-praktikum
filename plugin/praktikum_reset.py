"""Кнопка «Практикум: начать заново» — вернуть плату задания к начальному, неисправленному виду.

Файлы меняются при закрытом KiCad (иначе он перезапишет их при выходе), затем плата открывается снова.
"""
from praktikum_common import board_path, confirm, kicad_board, kicad_pid, run, show, start_switch
from praktikum_next import save_leaving


def main():
    _, board = kicad_board()
    path = board_path(board)
    if not (path.parent / ".praktikum").exists():
        show("Практикум", "Открытая плата — не задание практикума, сбрасывать нечего.", ok=False)
        return
    if not confirm("Практикум: начать заново",
                   "Вернуть плату задания к начальному, неисправленному виду?\n\n"
                   "Ваша исправленная плата сохранится в папке\n" + str(path.parent / "решения") + "\n\n"
                   "Зачёт за задание останется, подсказки начнутся сначала. KiCad закроется и откроет плату снова.",
                   "Начать заново"):
        return
    save_leaving(board, path, kicad_pid())
    start_switch(path, kicad_pid(), "reset")


if __name__ == "__main__":
    run(main)
