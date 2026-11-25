"""Переход к заданию: закрыть прежний KiCad, затем открыть плату и окно задания.

  pythonw praktikum_switch.py <плата.kicad_pcb> <pid KiCad, откуда нажата кнопка> [reset]

В Windows канал для плагинов (IPC) есть только у KiCad, запущенного первым; у второго окна
кнопки не работают и после закрытия первого. Поэтому KiCad всегда должен быть один.
Окна закрываются «крестиком»: о несохранённом KiCad спрашивает сам, отмена — переход отменён.
Отдельный процесс: он должен пережить закрываемый KiCad.
"""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import praktikum_common as pc
from praktikum_taskwin import KICAD_EXE, U, alive, exe_of_window, wt

U.GetWindow.restype = wt.HWND
U.GetWindow.argtypes = [wt.HWND, wt.UINT]
U.IsWindowEnabled.argtypes = U.IsWindow.argtypes = U.IsWindowVisible.argtypes = [wt.HWND]
GUI = KICAD_EXE - {"eeschema.exe"}  # у кого бывает канал для плагинов


def kicad_windows():
    """{pid: [(hwnd, заголовок), …]} — главные окна всех открытых KiCad."""
    out = {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(h, _):
        if U.IsWindowVisible(h) and not U.GetWindow(h, 4):  # 4 — GW_OWNER: у диалогов он есть
            pid, exe = exe_of_window(h)
            if exe in GUI:
                t = ctypes.create_unicode_buffer(300)
                U.GetWindowTextW(h, t, 300)
                if t.value:
                    out.setdefault(pid, []).append((h, t.value))
        return True
    U.EnumWindows(cb, 0)
    return out


class GuiInfo(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD)] + [
        (n, wt.HWND) for n in ("active", "focus", "capture", "menu", "moveSize", "caret")] + [("rc", wt.RECT)]


def press_esc(pid, name):
    """Снять инструмент в редакторе платы name: Esc его окну с фокусом. False — окно не найдено."""
    for hwnd, title in kicad_windows().get(pid, []):
        if name in title and "KiCad" not in title:
            info = GuiInfo()
            info.cbSize = ctypes.sizeof(info)
            U.GetGUIThreadInfo(U.GetWindowThreadProcessId(hwnd, None), ctypes.byref(info))
            if info.focus:
                scan = U.MapVirtualKeyW(0x1B, 0) << 16
                U.PostMessageW(info.focus, 0x100, 0x1B, 1 | scan)
                U.PostMessageW(info.focus, 0x101, 0x1B, 1 | scan | 0xC0000000)
                return True
    return False


def close_window(hwnd, wait=15):
    """Закрыть окно «крестиком». True — закрылось, False — отменено или не реагирует."""
    U.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    end, asked = time.time() + wait, False
    while time.time() < end:
        time.sleep(.2)
        if not U.IsWindow(hwnd) or not U.IsWindowVisible(hwnd):
            return True
        if not U.IsWindowEnabled(hwnd):      # KiCad спрашивает о сохранении: ждём ответа ученика
            asked, end = True, time.time() + wait
        elif asked:
            time.sleep(1)                    # ответ дан; сохранение может занять время
            return not U.IsWindow(hwnd) or not U.IsWindowVisible(hwnd)
    return False


def close_kicad(pid):
    """Закрыть KiCad целиком: сначала редакторы, последним — окно проекта. True — процесса больше нет."""
    for _ in range(6):
        wins = kicad_windows().get(pid, [])
        if not wins:
            break
        wins.sort(key=lambda w: "KiCad" in w[1])  # окно проекта: «имя — KiCad 10.0»
        if not close_window(wins[0][0]):
            return False
    end = time.time() + 20
    while alive(pid) and time.time() < end:
        time.sleep(.3)
    return not alive(pid)


def ask(text, ok):
    return pc.confirm("Практикум: следующее задание", text, ok)


def switch(pcb, pid, mode=""):
    """Перейти к плате. True — открыта, False — ученик отказался."""
    while pid and alive(pid) and not close_kicad(pid):
        if not ask("Прежнее окно KiCad не закрылось. Кнопки практикума работают, только когда открыт "
                   "один KiCad.\n\nСохраните или отмените изменения и нажмите «Продолжить».", "Продолжить"):
            return False
    while True:
        others = kicad_windows()
        if not others:
            break
        names = "\n".join("• " + t for wins in others.values() for _, t in wins)
        if not ask("Открыт ещё один KiCad:\n\n" + names + "\n\nКнопки практикума работают, только когда открыт "
                   "один KiCad. Закрыть эти окна? О несохранённых изменениях KiCad спросит сам.", "Закрыть их"):
            return False
        for other in others:
            close_kicad(other)
    if mode == "reset":
        res = pc.working("Возвращаю плату к началу…", lambda: pc.core("reset", pcb))
        if not res.get("ok"):
            pc.show("Практикум: начать заново", res.get("error", "ошибка") + "\n\nПлата осталась прежней.", ok=False)
    open_board(pcb)
    return True


def open_board(pcb):
    exe = Path(pc.config()["kicad_bin"]) / "pcbnew.exe"
    env = {k: v for k, v in os.environ.items() if not k.startswith("KICAD_API_")}
    proc = subprocess.Popen([str(exe), str(pcb)], cwd=str(Path(pcb).parent), env=env)
    pc.open_task(pcb, proc.pid)
    return proc


if __name__ == "__main__":
    pc.run(lambda: switch(sys.argv[1], int(sys.argv[2]), *sys.argv[3:4]))
