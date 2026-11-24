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


def api(call):
    """Выполнить команду KiCad; если KiCad занят — повторить, затем попросить нажать Esc.

    KiCad не принимает команды плагинов, пока активен инструмент (например, трассировщик
    после правки дорожки) или открыто окно настроек. Ожидание тут не помогает: нужен Esc.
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
    wx = _wx()
    if wx is None:
        return False
    dlg = wx.MessageDialog(None, "KiCad сейчас занят: активен инструмент (например, трассировка) "
                           "или открыто окно настроек.\n\n1. Щёлкните по окну редактора плат.\n"
                           "2. Нажмите Esc два раза (закройте открытые окна KiCad).\n"
                           "3. Вернитесь сюда и нажмите «Повторить».",
                           "Практикум: KiCad занят", wx.OK | wx.CANCEL | wx.ICON_INFORMATION | wx.STAY_ON_TOP)
    dlg.SetOKCancelLabels("Повторить", "Отмена")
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


def save(board):
    api(board.save)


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


def select_refs(board, refs):
    """Выделить детали на плате (подсказка «где»)."""
    if not refs:
        return 0
    want = set(refs)
    items = [fp for fp in api(board.get_footprints) if fp.reference_field.text.value in want]
    if items:
        api(board.clear_selection)
        api(lambda: board.add_to_selection(items))
    return len(items)


def run(main):
    """Запустить действие кнопки; любую ошибку показать окном (а не потерять молча)."""
    import traceback
    try:
        main()
    except Cancelled:
        say("Практикум: отменено — KiCad был занят.")
    except Exception:
        tb = traceback.format_exc()
        say("Практикум: ошибка\n" + tb)
        log = Path(config().get("workspace", HERE)) / "plugin-error.log" if (HERE / "config.json").exists() else HERE / "plugin-error.log"
        try:
            log.write_text(tb, encoding="utf-8")
        except Exception:
            pass
        show("Практикум: ошибка плагина",
             "Действие не выполнилось. Текст ошибки сохранён в\n" + str(log) + "\n\n" + tb[-1500:], ok=False)
