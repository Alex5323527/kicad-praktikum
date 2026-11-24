"""Общий код кнопок плагина «Практикум».

Плагин работает в своём Python-окружении (KiCad создаёт его сам, ставит kicad-python)
и говорит с открытым редактором плат через IPC API. Тяжёлую работу (DRC, проверка
ошибок) делает ядро в Python самого KiCad — у него есть модуль pcbnew. Пути к ядру и
к Python KiCad записывает установщик в config.json рядом с этим файлом.
"""
import json
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent


def config():
    with open(HERE / "config.json", encoding="utf-8-sig") as fh:
        return json.load(fh)


def say(text):
    """В KiCad 10.0.1+ вывод действия плагина показывается в сообщениях редактора."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(text, flush=True)


def kicad_board():
    from kipy import KiCad
    k = KiCad()
    return k, k.get_board()


def board_path(board):
    doc = board.document
    name = doc.board_filename
    p = Path(name)
    if not p.is_absolute():
        p = Path(doc.project.path) / name
    return p


def core(*args):
    """Запустить ядро: <Python KiCad> -m praktikum <args>. Вернуть JSON-ответ."""
    cfg = config()
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: без мигающей консоли
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    if cfg.get("workspace"):
        env["PRAKTIKUM_WORKSPACE"] = cfg["workspace"]
    r = subprocess.run([cfg["python"], "-m", "praktikum", *map(str, args)], cwd=cfg["core"],
                       capture_output=True, text=True, encoding="utf-8", env=env,
                       creationflags=flags, timeout=900)
    lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip().startswith("{")]
    if not lines:
        return {"ok": False, "error": (r.stderr or r.stdout or "ядро не ответило")[-1500:]}
    return json.loads(lines[-1])


def open_report(res):
    rep = res.get("report")
    if rep:
        webbrowser.open(Path(rep).as_uri())


def select_refs(board, refs):
    """Выделить детали на плате (подсказка «где»)."""
    if not refs:
        return 0
    want = set(refs)
    items = [fp for fp in board.get_footprints() if fp.reference_field.text.value in want]
    if items:
        board.clear_selection()
        board.add_to_selection(items)
    return len(items)
