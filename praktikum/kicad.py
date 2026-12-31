"""Переходник к KiCad: единственный модуль ядра, который импортирует pcbnew.

Зачем. Генератор заданий (defects.py) и его проверка (boardio.py) работают с платой через
модуль pcbnew встроенного Python KiCad. По документации разработчиков он устарел с KiCad 9
и в KiCad 11 уходит; на смену приходит IPC API (пакет kicad-python, kipy). Автопроверка
уроков pcbnew не использует (только файлы и kicad-cli) и переход переживёт.

Чтобы переход на KiCad 11 был заменой одного модуля, а не переписыванием генератора:
  1. Всё, что берётся прямо из pcbnew (загрузка и запись платы, новые дорожки, переходы,
     посадочные места, номера слоёв, заливка зон), — функции и константы этого модуля.
  2. Методы объектов платы (у дорожки, площадки, посадочного места…), которые вызывает ядро,
     перечислены в PROTOCOL. Это точный объём работы при переходе: каждый метод нужно
     будет повторить в обёртке над объектами kipy. Тест tests/test_layering.py следит, чтобы
     ядро не импортировало pcbnew в обход этого модуля и не начало вызывать методы, которых
     нет в списке (новый метод — сначала сюда, с пониманием, что его тоже придётся переносить).
"""
import importlib

import pcbnew as _m

# Номера слоёв не меняются при перезагрузке модуля — их можно взять один раз.
F_Cu, B_Cu = _m.F_Cu, _m.B_Cu
F_SilkS, B_SilkS = _m.F_SilkS, _m.B_SilkS
F_CrtYd, B_CrtYd = _m.F_CrtYd, _m.B_CrtYd
# Соединение площадки с зоной: «как у посадочного места» и «нет соединения»
ZONE_INHERITED, ZONE_NONE = _m.ZONE_CONNECTION_INHERITED, _m.ZONE_CONNECTION_NONE

# Методы и поля (m_…) объектов pcbnew, к которым обращается ядро вне этого модуля
# (defects.py, boardio.py, exercise.py). Методы, нужные только функциям ниже, сюда не входят.
PROTOCOL = frozenset("""
    Add AsString BBox BuildConnectivity FindFootprintByReference FindNet Flip GetArea
    GetBoardEdgesBoundingBox GetBottom GetBoundingBox GetClass GetConnectivity GetCourtyard
    GetDesignSettings GetEnd GetFPIDAsString GetFootprints GetFrontWidth GetIsRuleArea GetLayer
    GetLayerName GetLeft GetLength GetNet GetNetname GetNumber GetOrientation
    GetParentFootprint GetPosition GetReference GetRight GetSize GetStart GetTop GetTracks
    GetUnconnectedCount GetValue GetWidth IsFlipped IsOnLayer IsVisible Pads Reference Remove
    SetNet SetOrientation SetPosition SetReference SetValue SetWidth Zones
    GetDrillValue GetHeight GetStandardLayerName SetFrontWidth GetLocalZoneConnection SetLocalZoneConnection SetLayer
    m_TrackMinWidth m_Uuid m_ViasMinAnnularWidth
""".split())

_KEEP = []  # платы не освобождаются до конца процесса: SWIG KiCad падает на «висячих» объектах


def version():
    return _m.Version()


def _healthy(board):
    return hasattr(board, "GetFootprints") and hasattr(board, "BuildConnectivity")


def load_board(path):
    """LoadBoard с обходом «обезвоживания» SWIG (иногда возвращается голый SwigPyObject):
    тогда модуль перезагружается, и дальше все функции берут классы уже из нового."""
    global _m
    board = _m.LoadBoard(str(path))
    if not _healthy(board):
        _m = importlib.reload(_m)
        board = _m.LoadBoard(str(path))
        if not _healthy(board):
            raise RuntimeError("pcbnew вернул повреждённый объект платы; перезапустите проверку")
    _KEEP.append(board)
    return board


def save_board(board, path):
    _m.SaveBoard(str(path), board)


def fill_zones(board):
    """Залить все зоны (без этого связность считается по старой заливке). Возвращает объект
    заливки: держите его, пока не посчитана связность (так было устойчиво в KiCad 10.0.4)."""
    filler = _m.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    return filler


def vec(x, y):
    return _m.VECTOR2I(int(x), int(y))


def move(item, xy):
    item.SetPosition(vec(*xy))


def new_track(board, start, end, width, layer, net):
    """Новая дорожка (координаты и ширина — в нм) цепи net (объект цепи площадки или дорожки)."""
    t = _m.PCB_TRACK(board)
    t.SetStart(vec(*start))
    t.SetEnd(vec(*end))
    t.SetWidth(int(width))
    t.SetLayer(layer)
    t.SetNet(net)
    board.Add(t)
    return t


def new_via(board, pos, drill, diameter, net):
    """Новый сквозной переход. SetWidth без слоя в KiCad 10 вызывает отладочное окно —
    диаметр задаётся по внешнему слою (SetFrontWidth)."""
    v = _m.PCB_VIA(board)
    v.SetPosition(vec(*pos))
    v.SetDrill(int(drill))
    v.SetFrontWidth(int(diameter))
    v.SetNet(net)
    board.Add(v)
    return v


def load_footprint(lib_dir, name):
    """Посадочное место из библиотеки (папка *.pretty) или None."""
    return _m.FootprintLoad(str(lib_dir), name)
