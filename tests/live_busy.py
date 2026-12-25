"""Кнопки в НАСТОЯЩЕМ KiCad при включённом трассировщике (откроется окно редактора плат).

  "<KiCad>/bin/python.exe" tests/live_busy.py        (KiCad должен быть закрыт)

Создаёт задание «неразведённое соединение» во временной папке, открывает его в pcbnew и
нажимает кнопки «как ученик»: до исправления; после исправления БЕЗ сохранения и с включённым
трассировщиком. Прогресс и задания ученика не трогает. Окна плагина подменены записью текста.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
TMP = Path(tempfile.mkdtemp(prefix="praktikum_live_"))
os.environ["PRAKTIKUM_WORKSPACE"] = str(TMP / "ws")
sys.path[:0] = [str(ROOT), str(ROOT / "plugin")]

import praktikum_check  # noqa: E402
import praktikum_common as pc  # noqa: E402
import praktikum_hint  # noqa: E402
from kipy import KiCad  # noqa: E402
from kipy.board_types import Track  # noqa: E402
from kipy.geometry import Vector2  # noqa: E402

BIN = Path(sys.executable).parent
CFG = {"core": str(ROOT), "python": sys.executable, "kicad_bin": str(BIN), "workspace": str(TMP / "ws")}
pc.config = lambda: CFG
shown = []
(TMP / "ws").mkdir()
for m in (pc, praktikum_check, praktikum_hint):
    m.show = lambda title, text, report=None, ok=True: shown.append(text)
pc.ask_retry = lambda: shown.append("ВОПРОС ПРО ЗАНЯТОСТЬ") or False
fails = []


def expect(name, cond, info=""):
    print(("ОК    " if cond else "СБОЙ  ") + name, info if not cond else "")
    if not cond:
        fails.append(name)


def press(module):
    shown.clear()
    t = time.time()
    pc.run(module.main)
    text = " | ".join(shown).replace("\n", " ")
    print(f"      [{time.time() - t:.1f} с] {text[:170]}")
    return text


def segments(path):
    """Дорожки файла платы (в отдельном процессе: pcbnew здесь не загружаем)."""
    code = ("import json,pcbnew,sys; b=pcbnew.LoadBoard(sys.argv[1]); "
            "print(json.dumps([[t.GetStart().x,t.GetStart().y,t.GetEnd().x,t.GetEnd().y,t.GetWidth(),t.GetLayer(),"
            "t.GetNetname()] for t in b.GetTracks() if t.GetClass()=='PCB_TRACK']))")
    r = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, encoding="utf-8")
    return [tuple(x) for x in json.loads([ln for ln in r.stdout.splitlines() if ln.startswith("[")][-1])]


spec = {"id": "L01", "module": "m1", "level": 1, "defects": ["unrouted"], "boards": ["pic"], "seed": 7}
proc = None
try:
    from praktikum import curriculum, exercise
    from praktikum.paths import demos_dir
    pcb = exercise.generate(spec, dest_root=TMP / "ex")
    b = curriculum.board("pic")
    lost = list(set(segments(demos_dir() / b["dir"] / b["pcb"])) - set(segments(pcb)))
    expect("задание создано: удалена одна дорожка", len(lost) == 1, lost)
    proc = subprocess.Popen([str(BIN / "pcbnew.exe"), str(pcb)])
    board = None
    for _ in range(90):
        time.sleep(1)
        try:
            k = KiCad(timeout_ms=30000)
            board = k.get_board()
            board.get_tracks()
            break
        except Exception:
            board = None
    assert board is not None, "pcbnew не ответил"
    print("KiCad", k.get_version())
    time.sleep(2)

    t = press(praktikum_check)
    expect("до исправления: «исправлено 0 из 1»", "исправлено 0 из 1" in t, t)

    press(praktikum_hint)
    t = press(praktikum_hint)  # вторая ступень: «где», с выделением деталей
    expect("подсказка «где» выделила детали (в посадочных местах платы есть ReferencePoint)", "выделены на плате" in t, t)
    sel = board.get_selection_as_string()
    expect("KiCad подтверждает выделение", "footprint" in sel, sel[:200])

    x1, y1, x2, y2, w, layer, net = lost[0]
    like = next(tr for tr in board.get_tracks() if tr.net.name == net)
    tr = Track()
    tr.start, tr.end = Vector2.from_xy(x1, y1), Vector2.from_xy(x2, y2)
    tr.width, tr.net = w, like.net
    tr.layer = like.layer
    from kipy.proto.board.board_types_pb2 import BoardLayer
    tr.layer = BoardLayer.BL_F_Cu if layer == 0 else BoardLayer.BL_B_Cu
    board.create_items(tr)                       # исправили, НЕ сохранили
    k.run_action("pcbnew.InteractiveRouter.SingleTrack")  # трассировщик включён
    time.sleep(1.5)
    try:
        board.save()
        busy = False
    except Exception as exc:
        busy = pc.is_busy(exc)
    expect("трассировщик включён, KiCad отказывает в сохранении", busy)

    t = press(praktikum_hint)
    expect("подсказка при включённом трассировщике", "подсказки не нужны" in t, t)
    t = press(praktikum_check)
    expect("исправленная несохранённая плата: «выполнено»", "выполнено" in t, t)
    expect("напоминание про Ctrl+S", "Ctrl+S" in t, t)
    expect("вопросов про занятость не было", "ВОПРОС" not in t)
    try:
        board.save()
        still = False
    except Exception as exc:
        still = pc.is_busy(exc)
    expect("инструмент ученика не сбит (трассировщик всё ещё включён)", still)
    left = [f.name for f in pcb.parent.glob("_praktikum_check*")]
    expect("временных файлов в папке задания нет", not left, left)
finally:
    if proc:
        proc.kill()
        time.sleep(1)
    shutil.rmtree(TMP, ignore_errors=True)
print("ИТОГ:", "всё прошло" if not fails else f"сбоев {len(fails)}: {fails}")
sys.exit(bool(fails))
