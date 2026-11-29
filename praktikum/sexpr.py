"""Чтение и запись файлов KiCad (S-выражения) без модуля pcbnew.

Проверки уроков работают только с файлами и kicad-cli: модуль pcbnew устарел и в KiCad 11
уходит, а формат файлов остаётся.

Узел — список: первый элемент — имя (`str`), дальше атомы и вложенные узлы.
Строки в кавычках — `Q` (подкласс str), чтобы при записи вернуть кавычки.
"""
import re


class Q(str):
    """Строка, которая в файле была в кавычках."""


_TOK = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_ESC = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}


def _unescape(s):
    return re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), m.group(1)), s)


def loads(text):
    """Разобрать текст → корневой узел."""
    stack, cur = [], None
    pos, n = 0, len(text)
    root = None
    while pos < n:
        m = _TOK.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise ValueError(f"не разобрать S-выражение около символа {pos}")
        pos = m.end()
        if m.group(1):
            node = []
            if cur is not None:
                cur.append(node)
                stack.append(cur)
            cur = node
        elif m.group(2):
            if cur is None:
                raise ValueError("лишняя закрывающая скобка")
            if stack:
                cur = stack.pop()
            else:
                root, cur = cur, None
        elif m.group(3) is not None:
            cur.append(Q(_unescape(m.group(3))))
        else:
            cur.append(m.group(4))
    if cur is not None:
        raise ValueError("файл оборван: не хватает закрывающих скобок")
    return root


def load(path):
    with open(path, encoding="utf-8") as fh:
        return loads(fh.read())


def _atom(a):
    if isinstance(a, Q) or a == "" or re.search(r'[\s()"]', a):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return a


def dumps(node, indent=0):
    """Записать узел (с отступами табуляцией, как KiCad)."""
    if not isinstance(node, list):
        return _atom(node)
    simple = all(not isinstance(x, list) for x in node)
    if simple:
        return "(" + " ".join(_atom(x) for x in node) + ")"
    tab = "\t" * (indent + 1)
    parts = []
    head = []
    for x in node:
        if isinstance(x, list):
            parts.append("\n" + tab + dumps(x, indent + 1))
        elif parts:
            parts.append(" " + _atom(x))
        else:
            head.append(_atom(x))
    return "(" + " ".join(head) + "".join(parts) + "\n" + "\t" * indent + ")"


# --- поиск ---------------------------------------------------------------------

def name(node):
    return node[0] if isinstance(node, list) and node else None


def kids(node, key=None):
    """Дочерние узлы (с именем key, если задано)."""
    return [x for x in node[1:] if isinstance(x, list) and (key is None or (x and x[0] == key))]


def kid(node, key):
    for x in node[1:]:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def val(node, key, default=None):
    """Первое значение дочернего узла key: (key value ...) → value."""
    k = kid(node, key)
    return k[1] if k is not None and len(k) > 1 else default


def walk(node, key=None):
    """Все узлы дерева (в глубину), с именем key, если задано."""
    out = []
    todo = [node]
    while todo:
        x = todo.pop()
        if not isinstance(x, list):
            continue
        if key is None or (x and x[0] == key):
            out.append(x)
        todo.extend(reversed([y for y in x[1:] if isinstance(y, list)]))
    return out


def prop(node, pname, default=None):
    """Значение (property "pname" "value" ...) узла."""
    for p in kids(node, "property"):
        if len(p) > 2 and p[1] == pname:
            return p[2]
    return default


def xy(node, key="at"):
    """(at x y [angle]) → (x, y, angle) в мм; нет узла → None."""
    k = kid(node, key)
    if k is None:
        return None
    nums = []
    for v in k[1:4]:
        try:
            nums.append(float(v))
        except (TypeError, ValueError):
            break
    while len(nums) < 3:
        nums.append(0.0)
    return tuple(nums[:3])
