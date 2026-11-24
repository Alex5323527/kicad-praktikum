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
import tempfile
import time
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
    if sys.stdout is not None:
        print(text, flush=True)


class Cancelled(Exception):
    """Пользователь отказался ждать, пока KiCad освободится."""


BUSY_TRIES, BUSY_PAUSE = 8, 0.4  # короткие повторы (≈3 с) до вопроса пользователю


def is_busy(exc):
    """KiCad отклонил команду, потому что занят (команда НЕ выполнена — повтор безопасен)."""
    from kipy.errors import ApiError
    from kipy.proto.common import ApiStatusCode
    if not isinstance(exc, ApiError):
        return False
    return exc.code in (ApiStatusCode.AS_BUSY, ApiStatusCode.AS_NOT_READY) or "busy" in str(exc).lower()


def is_second_kicad(exc):
    """Нет связи с ЭТИМ KiCad: открыт второй экземпляр, а канал для плагинов — у первого.

    Первый жив — ответит «чужой токен»; первый уже закрыт — соединение отвергнуто.
    """
    from kipy.errors import ApiError, ConnectionError as NoConnection
    from kipy.proto.common import ApiStatusCode
    if isinstance(exc, ApiError):
        return exc.code == ApiStatusCode.AS_TOKEN_MISMATCH or "kicad_token" in str(exc)
    return isinstance(exc, NoConnection) and "connect" in str(exc).lower()


def api(call):
    """Выполнить команду KiCad; если KiCad занят — повторить, затем спросить пользователя.

    Через api() идут только команды, которые KiCad принимает и при активном инструменте
    (get_board, get_as_string), поэтому вопрос — запасной случай (открыто окно KiCad).
    """
    while True:
        for _ in range(BUSY_TRIES):
            try:
                return call()
            except Exception as exc:
                if not is_busy(exc):
                    raise
                time.sleep(BUSY_PAUSE)
        if not ask_retry():
            raise Cancelled()


def ask_retry():
    """Окно «KiCad занят»: True — повторить."""
    return confirm("Практикум: KiCad занят", "KiCad сейчас занят и не отвечает плагину.\n\n"
                   "Закройте открытые окна и диалоги KiCad, затем нажмите «Повторить».", "Повторить")


def confirm(title, text, ok):
    """Вопрос с кнопками <ok> / «Отмена». True — нажата <ok>."""
    wx = _wx()
    if wx is None:
        return False
    dlg = wx.MessageDialog(None, text, title, wx.OK | wx.CANCEL | wx.ICON_INFORMATION | wx.STAY_ON_TOP)
    dlg.SetOKCancelLabels(ok, "Отмена")
    answer = dlg.ShowModal()
    dlg.Destroy()
    return answer == wx.ID_OK


_APP = None


def _wx():
    """wxPython с одним на процесс приложением; None — если wx недоступен."""
    global _APP
    try:
        import wx
    except Exception:
        return None
    if _APP is None:
        _APP = wx.App(False)
    return wx


def kicad_board():
    from kipy import KiCad
    k = KiCad(timeout_ms=30000)  # по умолчанию 2 с — мало для сохранения большой платы
    return k, api(k.get_board)


def core_on_board(cmd, board):
    """Запустить команду ядра на ТЕКУЩЕМ содержимом платы. Вернуть (ответ, сохранена ли плата).

    KiCad отказывает в сохранении (AS_BUSY), пока активен инструмент — а после правки дорожки
    трассировщик обычно включён. Содержимое платы он при этом отдаёт, поэтому проверяется
    снимок: инструмент ученика не сбивается, Esc не нужен.
    """
    text = api(board.get_as_string)
    saved = True
    try:
        board.save()
    except Exception as exc:
        if not is_busy(exc):
            raise
        saved = False
    fd, snap = tempfile.mkstemp(suffix=".kicad_pcb", prefix="praktikum_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return core(cmd, board_path(board), snap), saved
    finally:
        try:
            os.remove(snap)
        except OSError:
            pass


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


def show(title, text, report=None, ok=True):
    """Окно результата поверх KiCad (wxPython из KiCad). Кнопки: «Открыть отчёт» / «Закрыть»."""
    wx = _wx()
    if wx is None:
        if report:
            webbrowser.open(Path(report).as_uri())
        return
    style = wx.CENTRE | wx.STAY_ON_TOP | (wx.ICON_INFORMATION if ok else wx.ICON_WARNING)
    if report:
        style |= wx.OK | wx.CANCEL
    else:
        style |= wx.OK
    dlg = wx.MessageDialog(None, text, title, style)
    if report:
        dlg.SetOKCancelLabels("Открыть отчёт", "Закрыть")
    dlg.Raise()
    answer = dlg.ShowModal()
    dlg.Destroy()
    if report and answer == wx.ID_OK:
        webbrowser.open(Path(report).as_uri())


def open_task(pcb, pid):
    """Открыть окно задания отдельным процессом. False — рядом с платой нет условия."""
    pcb = Path(pcb)
    if not (pcb.parent / "ЗАДАНИЕ.txt").exists():
        return False
    detached("praktikum_taskwin.py", pcb, pid or 0, config().get("workspace") or HERE)
    return True


def start_switch(pcb, pid):
    """Перейти к плате pcb: закрыть этот KiCad и открыть новый (отдельным процессом)."""
    detached("praktikum_switch.py", pcb, pid or 0)


def detached(script, *args):
    """Запустить скрипт плагина процессом, который переживёт и кнопку, и KiCad."""
    cfg = config()
    py = Path(cfg["kicad_bin"]) / ("pythonw.exe" if os.name == "nt" else "python3")
    if not py.exists():
        py = Path(cfg["python"])
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED | NEW_PROCESS_GROUP
    subprocess.Popen([str(py), str(HERE / script), *map(str, args)], creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kicad_pid():
    """PID KiCad, запустившего кнопку (между ними — запускатель окружения Python). 0 — не найден."""
    if os.name != "nt":
        return 0
    import ctypes
    import ctypes.wintypes as wt

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("pid", wt.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD),
                    ("parent", wt.DWORD), ("pri", wt.LONG), ("flags", wt.DWORD), ("exe", wt.WCHAR * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    for fn in (k.Process32FirstW, k.Process32NextW):
        fn.argtypes = [wt.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    snap = k.CreateToolhelp32Snapshot(2, 0)
    e, procs = Entry(), {}
    e.dwSize = ctypes.sizeof(Entry)
    more = k.Process32FirstW(snap, ctypes.byref(e))
    while more:
        procs[e.pid] = (e.parent, e.exe.lower())
        more = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    pid = os.getpid()
    for _ in range(6):
        pid = procs.get(pid, (0, ""))[0]
        if procs.get(pid, (0, ""))[1] in ("pcbnew.exe", "kicad.exe"):
            return pid
    return 0


def select_items(board, uuids):
    """Выделить детали на плате по идентификаторам. Вернуть, сколько выделено; 0 — нечего или нельзя.

    Выделение — дополнение к подсказке: в её тексте уже есть обозначения и координаты, поэтому
    отказ KiCad (активен инструмент) или сбой библиотеки не должны отнимать текст у ученика.
    board.get_footprints()/add_to_selection() не годятся: kicad-python 0.8 разбирает содержимое
    деталей и падает на неизвестных ему объектах (ReferencePoint на плате pic_programmer).
    """
    if not uuids:
        return 0
    try:
        from kipy.proto.common.commands import editor_commands_pb2 as ed
        board.clear_selection()
        cmd = ed.AddToSelection()
        cmd.header.document.CopyFrom(board.document)
        for u in uuids:
            cmd.items.add().value = u
        return len(board.client.send(cmd, ed.SelectionResponse).items)
    except Exception as exc:
        say(f"Практикум: детали не выделены ({type(exc).__name__}: {exc})")
        return 0


def _is_second(exc):
    try:
        return is_second_kicad(exc)
    except ImportError:
        return False


def offer_reopen():
    """Кнопка нажата во втором KiCad: объяснить и предложить исправить."""
    if not confirm("Практикум: открыто два KiCad",
                   "Кнопки практикума работают, только когда открыт один KiCad, а это окно открыто вторым.\n\n"
                   "Закрыть KiCad и открыть текущее задание заново? О несохранённых изменениях KiCad спросит сам — "
                   "ответьте «Сохранить», чтобы не потерять исправления.", "Открыть заново"):
        return
    res = core("next")
    if res.get("path"):
        start_switch(res["path"], kicad_pid())
    else:
        show("Практикум", res.get("text") or res.get("error", "ошибка"), ok=False)


def run(main):
    """Запустить действие кнопки; любую ошибку показать окном (а не потерять молча)."""
    import traceback
    try:
        main()
    except Cancelled:
        say("Практикум: отменено — KiCad был занят.")
    except Exception as exc:
        if os.name == "nt" and _is_second(exc):
            offer_reopen()
            return
        tb = traceback.format_exc()
        say("Практикум: ошибка\n" + tb)
        log = Path(config().get("workspace", HERE)) / "plugin-error.log" if (HERE / "config.json").exists() else HERE / "plugin-error.log"
        try:
            log.write_text(tb, encoding="utf-8")
        except Exception:
            pass
        show("Практикум: ошибка плагина",
             "Действие не выполнилось. Текст ошибки сохранён в\n" + str(log) + "\n\n" + tb[-1500:], ok=False)
