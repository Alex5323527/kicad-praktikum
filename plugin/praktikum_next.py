"""Кнопка «Практикум: следующее задание» — создать следующее задание программы и открыть его."""
import os
import subprocess
from pathlib import Path

from praktikum_common import config, core, say


def main():
    res = core("next")
    if not res.get("ok"):
        say("Практикум: " + res.get("error", "ошибка"))
        return
    if res.get("done"):
        say("Практикум: " + res["text"])
        return
    pcb = Path(res["path"])
    say(f"Практикум: задание {res['id']} — {pcb}. Открываю в отдельном окне редактора плат; "
        f"условие — в файле ЗАДАНИЕ.txt рядом с платой.")
    exe = Path(config()["kicad_bin"]) / ("pcbnew.exe" if os.name == "nt" else "pcbnew")
    try:
        subprocess.Popen([str(exe), str(pcb)], cwd=str(pcb.parent))
    except OSError as exc:
        say(f"Не удалось открыть редактор ({exc}). Откройте файл вручную: {pcb}")
    task = pcb.parent / "ЗАДАНИЕ.txt"
    if task.exists() and os.name == "nt":
        os.startfile(str(task))


if __name__ == "__main__":
    main()
