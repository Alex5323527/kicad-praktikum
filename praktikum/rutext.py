"""Числа в сообщениях для ученика — по правилам русского текста, как в курсе: десятичная запятая
(«0,4 мм», а не «0.4 мм»), координаты через точку с запятой («X = 178,44; Y = 90,17»).

Меняются только числа, за которыми стоит единица измерения, и координаты X/Y: в остальном
тексте точка может быть частью имени файла, версии или посадочного места
(«MountingHole_3.2mm_M3», «KiCad 10.0»), и её трогать нельзя."""
import re

UNITS = (r"мм²|мм|мкм|мил|кОм|МОм|мОм|Ом|нГн|мкГн|мкФ|нФ|пФ|мкс|мс|нс|пс|кГц|МГц|ГГц|Гц|мВт|Вт|мА|мкА|А|мВ|мкВ|В"
         r"|°C|%")
_NUM_UNIT = re.compile(r"(?<![\w.])(\d+)\.(\d+)(?=\s?(?:" + UNITS + r")(?![\w]))")
_RANGE = re.compile(r"(?<![\w.])(\d+)\.(\d+)(?=\s?[–-]\s?\d+[.,]\d+\s?(?:" + UNITS + r")(?![\w]))")
_PM = re.compile(r"(?<![\w.])(\d+)\.(\d+)(?=\s?±)")
_TIMES = re.compile(r"(?<![\w.])(\d+)\.(\d+)(?=\s?×\s?\d+(?:[.,]\d+)?\s?(?:" + UNITS + r")(?![\w]))")
_XY = re.compile(r"X\s?=\s?(-?\d+(?:\.\d+)?),\s?Y\s?=\s?(-?\d+(?:\.\d+)?)")


def num(x):
    """Число с десятичной запятой: 178.44 -> «178,44»."""
    return str(x).replace(".", ",")


def ru(text):
    """Привести числа в строке к русской записи. Не строки возвращаются как есть."""
    if not isinstance(text, str):
        return text
    text = _XY.sub(lambda m: f"X = {num(m.group(1))}; Y = {num(m.group(2))}", text)
    for pat in (_RANGE, _PM, _TIMES, _NUM_UNIT):
        text = pat.sub(r"\1,\2", text)
    return text


def ru_lessons(lessons):
    """Перевести на месте тексты описаний уроков: названия, задания, проверки, подсказки «Как»."""
    for L in lessons:
        L["title"] = ru(L["title"])
        L["manual"] = [ru(m) for m in L.get("manual") or []]
        for t in L["tasks"]:
            t["title"] = ru(t["title"])
            for c in t["checks"]:
                c["text"], c["how"] = ru(c["text"]), ru(c["how"])
    return lessons
