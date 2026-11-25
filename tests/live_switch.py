"""Переход между заданиями в НАСТОЯЩЕМ KiCad (откроются окна pcbnew; KiCad должен быть закрыт).

  "<KiCad>/bin/python.exe" tests/live_switch.py

Трогает только запущенные тестом процессы; вопросы практикума подменены ответами.
"""
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.path.insert(0, str(ROOT / "plugin"))
import praktikum_common as pc  # noqa: E402
import praktikum_next  # noqa: E402
import praktikum_switch as sw  # noqa: E402
import praktikum_taskwin as tw  # noqa: E402
from kipy import KiCad  # noqa: E402

BIN = Path(sys.executable).parent
TMP = Path(tempfile.mkdtemp(prefix="praktikum_sw_"))
pc.config = lambda: {"core": str(ROOT), "python": sys.executable, "kicad_bin": str(BIN), "workspace": str(TMP)}
U = ctypes.windll.user32
fails, pids, asked, answers = [], [], [], []
assert not sw.kicad_windows(), "закройте KiCad"


def expect(name, cond, info=""):
    print(("ОК    " if cond else "СБОЙ  ") + name, "" if cond else info)
    if not cond:
        fails.append(name)


def ask(text, ok):
    asked.append(text)
    return answers.pop(0) if answers else False


sw.ask = ask
real_open = sw.open_board


def open_board(pcb):
    p = real_open(pcb)
    pids.append(p.pid)
    return p


sw.open_board = open_board


def wait(cond, sec=90):
    end = time.time() + sec
    while time.time() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        time.sleep(.5)
    return False


def board(timeout=3000):
    return KiCad(timeout_ms=timeout).get_board()


def make(n, demo, name):
    d = TMP / "ex" / f"{n}-{demo}"
    shutil.copytree(BIN.parent / "share" / "kicad" / "demos" / demo, d)
    (d / "ЗАДАНИЕ.txt").write_text(f"Задание {n}", encoding="utf-8")
    return d / name


def ready(name):
    return wait(lambda: board().name == name and not time.sleep(4))


def dirty_with_router(name):
    """Несохранённое изменение + включённый трассировщик — как сразу после правки."""
    k = KiCad(timeout_ms=30000)
    b = k.get_board()
    t = b.get_tracks()[0]
    b.remove_items(t)
    k.run_action("pcbnew.InteractiveRouter.SingleTrack")
    time.sleep(2)


def answer_save_prompt(pid, key):
    """Ответить на вопрос KiCad о сохранении (Esc — отмена, N — не сохранять)."""
    def work():
        for _ in range(60):
            time.sleep(.5)
            found = []

            @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
            def cb(h, _):
                if U.IsWindowVisible(h) and tw.exe_of_window(h)[0] == pid and U.GetWindow(h, 4):
                    found.append(h)
                return True
            U.EnumWindows(cb, 0)
            for h in found:
                if key == "esc":
                    U.PostMessageW(h, 0x10, 0, 0)
                else:
                    kids = []

                    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
                    def cc(c, _):
                        b = ctypes.create_unicode_buffer(100)
                        U.GetWindowTextW(c, b, 100)
                        kids.append((c, b.value))
                        return True
                    U.EnumChildWindows(wt.HWND(h), cc, 0)
                    for c, t in kids:
                        if "iscard" in t or "е сохранять" in t:
                            U.PostMessageW(c, 0x00F5, 0, 0)  # BM_CLICK
            if found:
                prompts.append([1])
                return
    th = threading.Thread(target=work, daemon=True)
    th.start()
    return th


prompts = []
try:
    a, b, c = (make("911", "ecc83", "ecc83-pp.kicad_pcb"), make("912", "pic_programmer", "pic_programmer.kicad_pcb"),
               make("913", "ecc83", "ecc83-pp_v2.kicad_pcb"))
    open_board(a)
    assert ready(a.name)

    print("— 1. сохранённая плата")
    board().save()
    t0 = time.time()
    ok = sw.switch(b, pids[0])
    expect("переход выполнен без вопросов и быстро", ok and not asked and time.time() - t0 < 15,
           (asked, round(time.time() - t0)))
    expect("прежний KiCad закрыт", not tw.alive(pids[0]))
    expect("кнопки в новом окне на связи (IPC отвечает новой платой)", ready(b.name))
    expect("окно нового задания открыто", wait(lambda: "912" in tw.task_windows()[0][1], 15), tw.task_windows())

    print("— 2. несохранённая правка, трассировщик включён; ученик отменяет закрытие")
    dirty_with_router(b.name)
    th = answer_save_prompt(pids[1], "esc")
    ok = sw.switch(c, pids[1])
    th.join(1)
    expect("KiCad спросил о сохранении", bool(prompts))
    expect("переход отменён, работа на месте", not ok and tw.alive(pids[1]) and len(pids) == 2, (ok, asked))

    print("— 3. та же плата; «не сохранять»")
    prompts.clear()
    th = answer_save_prompt(pids[1], "discard")
    ok = sw.switch(c, pids[1])
    expect("переход выполнен", ok and not tw.alive(pids[1]), asked)
    expect("IPC отвечает новой платой", ready(c.name))

    print("— 4. кнопка «следующее» сразу после правки: трассировщик включён")
    dirty_with_router(c.name)
    size = len(c.read_text(encoding="utf-8"))
    prompts.clear()
    th = answer_save_prompt(pids[2], "discard")
    expect("плата сохранена сама, без участия ученика", praktikum_next.save_leaving(board(), c, pids[2]))
    expect("правка попала в файл", len(c.read_text(encoding="utf-8")) != size)
    t0 = time.time()
    ok = sw.switch(a, pids[2])
    expect("KiCad не спрашивал о сохранении, переход быстрый", ok and not prompts and time.time() - t0 < 15,
           (prompts, round(time.time() - t0)))
    assert ready(a.name)
    board().save()

    print("— 5. открыт второй KiCad")
    p = subprocess.Popen([str(BIN / "pcbnew.exe"), str(b)])
    pids.append(p.pid)
    assert wait(lambda: p.pid in sw.kicad_windows())
    time.sleep(8)
    try:
        KiCad(kicad_token="чужой", timeout_ms=3000).get_board()
        second = False
    except Exception as exc:
        second = pc.is_second_kicad(exc)
    expect("«чужой токен» распознан как второй KiCad", second)
    asked.clear()
    answers[:] = [True]
    first = pids[3]
    answers_prompt = answer_save_prompt(p.pid, "discard")
    ok = sw.switch(c, p.pid)
    expect("спросили про лишний KiCad и закрыли оба", ok and len(asked) == 1 and not tw.alive(first)
           and not tw.alive(p.pid), asked)
    expect("IPC отвечает новой платой", ready(c.name))
    os.kill(pids[-1], 9)
    time.sleep(3)
    try:
        board()
        refused = False
    except Exception as exc:
        refused = pc.is_second_kicad(exc)
    expect("«нет связи» распознано", refused)
finally:
    for pid in pids:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
    time.sleep(2)
    shutil.rmtree(TMP, ignore_errors=True)
print("ИТОГ:", "всё прошло" if not fails else f"сбоев {len(fails)}: {fails}")
sys.exit(bool(fails))
