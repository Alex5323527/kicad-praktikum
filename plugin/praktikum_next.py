"""Кнопка «Практикум: следующее задание» — создать следующее задание и перейти к нему.

Прежний редактор закрывается (см. praktikum_switch.py): в Windows кнопки работают только
в одном, первом открытом KiCad.
"""
import os
import subprocess
from pathlib import Path

from praktikum_common import (board_path, config, core, is_busy, is_second_kicad, kicad_board, kicad_pid, open_task,
                              run, say, show, start_switch)


def current_board():
    """(плата, путь) открытого задания; (None, None), если это второй KiCad без связи с плагином."""
    try:
        _, board = kicad_board()
        return board, board_path(board)
    except Exception as exc:
        if not is_second_kicad(exc):
            raise
        return None, None


def main():
    board, path = current_board()
    res = core("next")
    if not res.get("ok"):
        show("Практикум", res.get("error", "ошибка"), ok=False)
        return
    if res.get("done"):
        show("Практикум", res["text"])
        return
    pcb = Path(res["path"])
    if path and os.path.normcase(path.resolve()) == os.path.normcase(pcb.resolve()):
        open_task(pcb, kicad_pid())
        show("Практикум", f"Задание {res['id']} ещё не пройдено.\n\nИсправьте ошибки и нажмите «Практикум: проверить» — "
             "после этого откроется следующее.")
        return
    if path and (path.parent / ".praktikum").exists():  # чужую плату без спроса не сохраняем
        try:
            board.save()
        except Exception as exc:
            if not is_busy(exc):
                raise  # занят — о сохранении спросит сам KiCad при закрытии
    say(f"Практикум: задание {res['id']} — {pcb}")
    if os.name == "nt":
        start_switch(pcb, kicad_pid())
    else:
        subprocess.Popen([str(Path(config()["kicad_bin"]) / "pcbnew"), str(pcb)], cwd=str(pcb.parent),
                         env={k: v for k, v in os.environ.items() if not k.startswith("KICAD_API_")})


if __name__ == "__main__":
    run(main)
