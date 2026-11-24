"""Окно задания: условие всегда под рукой, поверх редактора плат.

  pythonw praktikum_taskwin.py <плата.kicad_pcb> <pid KiCad или 0> <рабочая папка>

Отдельный процесс, а не сообщение: редактор плат открывается несколько секунд и накрывает
обычное окно. Это окно
  - держится поверх KiCad и не отбирает у него фокус;
  - уходит назад, когда активна другая программа (браузер и т. п.);
  - помнит место и размер, закрывается вместе с KiCad;
  - одно на практикум: новое задание заменяет старое.
"""
import ctypes
import json
import os
import sys
from pathlib import Path

import wx

PREFIX = "Практикум · задание"
NT = os.name == "nt"
if NT:
    import ctypes.wintypes as wt
    U, K = ctypes.windll.user32, ctypes.windll.kernel32
    U.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
    U.GetForegroundWindow.restype = wt.HWND
    U.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    K.OpenProcess.restype = wt.HANDLE
    K.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    K.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    K.CloseHandle.argtypes = [wt.HANDLE]
    K.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
KICAD_EXE = {"pcbnew.exe", "kicad.exe", "eeschema.exe"}
TOPMOST, KEEP = -1, 0x0001 | 0x0002 | 0x0010  # NOSIZE | NOMOVE | NOACTIVATE


def exe_of_window(hwnd):
    """(pid, имя программы) окна."""
    pid = wt.DWORD()
    U.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = K.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if not h:
        return pid.value, ""
    buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
    ok = K.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    K.CloseHandle(h)
    return pid.value, os.path.basename(buf.value).lower() if ok else ""


def task_windows():
    """Открытые окна заданий: [(hwnd, заголовок)] — только наши (класс окна wxWidgets)."""
    if not NT:
        return []
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(h, _):
        t, c = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100)
        U.GetWindowTextW(h, t, 300)
        if t.value.startswith(PREFIX):
            U.GetClassNameW(h, c, 100)
            if c.value.startswith("wxWindow"):
                out.append((h, t.value))
        return True
    U.EnumWindows(cb, 0)
    return out


class TaskFrame(wx.Frame):
    def __init__(self, title, text, kicad_pid, state_file):
        super().__init__(None, title=title, style=wx.DEFAULT_FRAME_STYLE | wx.STAY_ON_TOP)
        self.state_file, self.kicad_pid, self.on_top = state_file, kicad_pid, True
        panel = wx.Panel(self)
        body = wx.TextCtrl(panel, value=text, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.BORDER_NONE)
        body.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_INFOBK))
        body.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_INFOTEXT))
        font = body.GetFont()
        font.SetPointSize(font.GetPointSize() + 2)
        body.SetFont(font)
        body.SetInsertionPoint(0)
        note = wx.StaticText(panel, label="Закрыли окно? Откройте снова кнопкой «Практикум: задание».")
        box = wx.BoxSizer(wx.VERTICAL)
        box.Add(body, 1, wx.EXPAND | wx.ALL, 6)
        box.Add(note, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        panel.SetSizer(box)
        self.SetMinSize(self.FromDIP(wx.Size(260, 140)))
        self.place()
        self.Bind(wx.EVT_CLOSE, self.on_close)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.tick)
        self.timer.Start(400)

    def place(self):
        """Прежние место и размер; впервые — слева внизу основного экрана."""
        area = wx.Display(0).GetClientArea()
        size = self.FromDIP(wx.Size(520, 290))
        rect = wx.Rect(area.x + self.FromDIP(70), area.GetBottom() - size.height - self.FromDIP(110),
                       size.width, size.height)
        try:
            saved = wx.Rect(*json.loads(self.state_file.read_text(encoding="utf-8")))
            # строка заголовка должна быть на подключённом экране, иначе окно не найти
            if wx.Display.GetFromPoint(wx.Point(saved.x + saved.width // 2, saved.y + 15)) != wx.NOT_FOUND:
                rect = saved
        except (OSError, ValueError, TypeError):
            pass
        self.SetSize(rect)

    def on_close(self, event):
        self.timer.Stop()
        if not self.IsIconized():
            try:
                self.state_file.write_text(json.dumps(list(self.GetRect().Get())), encoding="utf-8")
            except OSError:
                pass
        event.Skip()

    def tick(self, _):
        if not NT:
            return
        if self.kicad_pid and not alive(self.kicad_pid):
            self.Close()
            return
        fg = U.GetForegroundWindow()
        if not fg:
            return
        pid, exe = exe_of_window(fg)
        if pid == os.getpid():
            return
        me = self.GetHandle()
        if exe in KICAD_EXE:
            if not self.on_top:
                U.SetWindowPos(me, TOPMOST, 0, 0, 0, 0, KEEP)
                self.on_top = True
        elif self.on_top:
            U.SetWindowPos(me, fg, 0, 0, 0, 0, KEEP)  # сразу за окно другой программы
            self.on_top = False


def alive(pid):
    h = K.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    running = K.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT
    K.CloseHandle(h)
    return running


def main(pcb, kicad_pid, workspace):
    folder = Path(pcb).resolve().parent
    text = (folder / "ЗАДАНИЕ.txt").read_text(encoding="utf-8")
    title = f"{PREFIX} {folder.name}"
    app = wx.App(False)
    for hwnd, other in task_windows():
        if other == title:  # уже открыто — показать его, а не второе такое же
            U.ShowWindow(hwnd, 9)  # SW_RESTORE
            U.SetWindowPos(hwnd, TOPMOST, 0, 0, 0, 0, KEEP)
            return
        U.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: прошлое задание
    frame = TaskFrame(title, text, int(kicad_pid), Path(workspace) / "taskwin.json")
    frame.ShowWithoutActivating()
    app.MainLoop()


if __name__ == "__main__":
    main(*sys.argv[1:4])
