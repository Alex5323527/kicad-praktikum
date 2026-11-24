"""Кнопка «Практикум: следующее задание» — создать следующее задание программы и открыть его."""
import os
import subprocess
from pathlib import Path

from praktikum_common import config, core, open_task, run, say, show


def main():
    res = core("next")
    if not res.get("ok"):
        say("Практикум: " + res.get("error", "ошибка"))
        show("Практикум", res.get("error", "ошибка"), ok=False)
        return
    if res.get("done"):
        say("Практикум: " + res["text"])
        show("Практикум", res["text"])
        return
    pcb = Path(res["path"])
    say(f"Практикум: задание {res['id']} — {pcb}")
    exe = Path(config()["kicad_bin"]) / ("pcbnew.exe" if os.name == "nt" else "pcbnew")
    # у нового редактора свой адрес IPC: адрес прежнего KiCad ему не передаём
    env = {k: v for k, v in os.environ.items() if not k.startswith("KICAD_API_")}
    try:
        pid = subprocess.Popen([str(exe), str(pcb)], cwd=str(pcb.parent), env=env).pid
    except OSError as exc:
        show("Практикум", f"Не удалось открыть редактор ({exc}). Откройте файл вручную:\n{pcb}", ok=False)
        return
    open_task(pcb, pid)


if __name__ == "__main__":
    run(main)
