"""Кнопка «Практикум: задание» — снова открыть окно с условием задания открытой платы."""
from praktikum_common import board_path, kicad_board, kicad_pid, open_task, run, show


def main():
    _, board = kicad_board()
    if not open_task(board_path(board), kicad_pid()):
        show("Практикум", "Открытая плата — не задание практикума и не проект урока курса (имена проектов уроков — README.md, «Автопроверка уроков курса»).\n\n"
             "Откройте плату задания или нажмите «Практикум: следующее задание».", ok=False)


if __name__ == "__main__":
    run(main)
