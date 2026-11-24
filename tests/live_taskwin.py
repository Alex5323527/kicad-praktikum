"""Окно задания рядом с НАСТОЯЩИМ KiCad (откроется редактор плат; KiCad должен быть закрыт).

  "<KiCad>/bin/python.exe" tests/live_taskwin.py [снимок.png]
"""
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.path.insert(0, str(ROOT / "plugin"))
import praktikum_common as pc  # noqa: E402
import praktikum_next  # noqa: E402
import praktikum_taskwin as tw  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="praktikum_tw_"))
BIN = Path(sys.executable).parent
pc.config = praktikum_next.config = lambda: {"core": str(ROOT), "python": sys.executable,
                                             "kicad_bin": str(BIN), "workspace": str(TMP)}
U = ctypes.windll.user32
U.GetWindow.restype = wt.HWND
U.GetWindow.argtypes = [wt.HWND, wt.UINT]
U.GetTopWindow.restype = wt.HWND
U.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
fails, pids = [], []


def expect(name, cond, info=""):
    print(("ОК    " if cond else "СБОЙ  ") + name, "" if cond else info)
    if not cond:
        fails.append(name)


def wait(cond, sec=60):
    end = time.time() + sec
    while time.time() < end:
        if cond():
            return True
        time.sleep(.3)
    return False


def zorder():
    out, h = [], U.GetTopWindow(None)
    while h:
        if U.IsWindowVisible(h):
            out.append(h)
        h = U.GetWindow(h, 2)
    return out


def title(h):
    b = ctypes.create_unicode_buffer(300)
    U.GetWindowTextW(h, b, 300)
    return b.value


def editor(pid):
    return next((h for h in zorder() if tw.exe_of_window(h)[0] == pid and " — " in title(h)), None)


def make(n, demo):
    folder = TMP / "ex" / f"{n}-{demo}"
    shutil.copytree(BIN.parent / "share" / "kicad" / "demos" / demo, folder)
    (folder / "ЗАДАНИЕ.txt").write_text(
        f"Задание {n} · Модуль 1. Трассировка и DRC (уроки 6–8)\nУровень 1: одна ошибка; тип и место подсказаны\n"
        "Плата: программатор PIC, 2 слоя\n\nОшибок на плате: 1.\n  1. неразведённое соединение (урок 6)\n"
        "     Разрыв в цепи VCC около точки X=178.44, Y=90.17 мм (рядом детали J2, P1, R11).\n\n"
        "Исправьте и нажмите «Практикум: проверить» в редакторе плат.", encoding="utf-8")
    return next(folder.glob("*.kicad_pcb"))


def press_next(pcb):
    real = pc.subprocess.Popen

    def popen(cmd, **kw):
        p = real(cmd, **kw)
        if "pcbnew" in cmd[0]:
            pids.append(p.pid)
        return p
    praktikum_next.core = lambda *_: {"ok": True, "path": str(pcb), "id": "x"}
    pc.subprocess.Popen = praktikum_next.subprocess.Popen = popen
    try:
        praktikum_next.main()
    finally:
        pc.subprocess.Popen = praktikum_next.subprocess.Popen = real


try:
    a, b = make("901", "pic_programmer"), make("902", "ecc83")
    press_next(a)
    expect("окно задания появилось", wait(lambda: tw.task_windows(), 15))
    expect("редактор плат открылся", wait(lambda: editor(pids[0]), 90))
    time.sleep(6)  # редактор дорисовал панели и взял фокус — раньше он тут накрывал задание
    z, h = zorder(), tw.task_windows()[0][0]
    ed = editor(pids[0])
    expect("после открытия редактора задание поверх него", z.index(h) < z.index(ed), [title(x) for x in z[:6]])
    fg = U.GetForegroundWindow()
    print("      активное окно:", tw.exe_of_window(fg)[1])
    expect("задание не отобрало фокус", fg != h)
    if len(sys.argv) > 1:
        from PIL import ImageGrab
        r = wt.RECT()
        U.GetWindowRect(wt.HWND(h), ctypes.byref(r))
        ImageGrab.grab((r.left, r.top, r.right, r.bottom), all_screens=True).save(sys.argv[1])

    expect("кнопка «задание»: второе окно не плодится", pc.open_task(a, pids[0]) and not time.sleep(3)
           and len(tw.task_windows()) == 1)
    U.PostMessageW(h, 0x10, 0, 0)
    expect("окно закрывается", wait(lambda: not tw.task_windows(), 10))
    pc.open_task(a, pids[0])
    expect("кнопка «задание»: закрытое окно открывается снова", wait(lambda: len(tw.task_windows()) == 1, 15))
    expect("место окна запомнено", (TMP / "taskwin.json").exists())

    press_next(b)
    expect("новое задание заменило старое",
           wait(lambda: [t for _, t in tw.task_windows()] == [f"{tw.PREFIX} 902-ecc83"], 20), tw.task_windows())
    expect("второй редактор открылся", wait(lambda: editor(pids[1]), 90))
    os.kill(pids[1], 9)
    expect("KiCad закрыт — окно задания закрылось", wait(lambda: not tw.task_windows(), 10), tw.task_windows())
    expect("обычная плата: условия нет", not pc.open_task(BIN / "x.kicad_pcb", 0))
finally:
    for p in pids:
        try:
            os.kill(p, 9)
        except OSError:
            pass
    time.sleep(2)
    shutil.rmtree(TMP, ignore_errors=True)
print("ИТОГ:", "всё прошло" if not fails else f"сбоев {len(fails)}: {fails}")
sys.exit(bool(fails))
