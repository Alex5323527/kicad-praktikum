"""Задания: генерация из эталона, проверка, подсказки, прогресс ученика."""
import base64
import contextlib
import json
import os
import random
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from . import curriculum
from .boardio import drc, load, save, unconnected
from .defects import REGISTRY
from .paths import demos_dir, workspace

EX_FILE = ".praktikum"  # описание задания рядом с платой (base64, чтобы не подсматривать случайно)
SKIP_COPY = {"3d_shapes", "3dshapes", "packages3d", "plots", "gerbers"}


# --- прогресс ------------------------------------------------------------------

def progress_path():
    return workspace() / "progress.json"


def load_progress():
    try:
        return json.loads(progress_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"exercises": {}}


def save_progress(p):
    progress_path().write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")


# --- описание задания ------------------------------------------------------------

def write_meta(folder, meta):
    raw = json.dumps(meta, ensure_ascii=False).encode("utf-8")
    (Path(folder) / EX_FILE).write_bytes(base64.b64encode(raw))


def read_meta(board_path):
    f = Path(board_path).resolve().parent / EX_FILE
    if not f.exists():
        return None
    return json.loads(base64.b64decode(f.read_bytes()).decode("utf-8"))


# --- генерация -------------------------------------------------------------------

def generate(spec, dest_root=None, tries=6):
    """Создать задание по записи программы. Возвращает путь к .kicad_pcb или None.

    Каждая попытка (плата × случайное зерно) — в отдельном процессе: привязки pcbnew
    KiCad 10 падают после многих загрузок/сохранений плат в одном процессе.
    """
    dest_root = Path(dest_root or workspace() / "exercises")
    CRASHES.clear()
    for attempt in range(tries):
        order = spec["boards"][:]
        random.Random(spec["seed"] * 7919 + attempt).shuffle(order)
        for bkey in order:
            res = _isolated_try(spec, bkey, spec["seed"] * 7919 + attempt, dest_root)
            if res:
                return Path(res)
    return None


CRASHES = []  # падения подпроцессов: отличать «места для ошибки нет» от «процесс упал»


def _isolated(expr, what):
    """Вычислить выражение в отдельном процессе Python KiCad → результат (JSON) или None при падении."""
    import subprocess
    import sys
    code = ("import json,sys,random; from pathlib import Path; sys.stdout.reconfigure(encoding='utf-8'); "
            "from praktikum import exercise, curriculum; "
            f"print(json.dumps({{'result': {expr}}}, default=str))")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parent.parent),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ),
                       timeout=900, creationflags=0x08000000 if os.name == "nt" else 0)
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith('{"result"')]
    if not lines:
        CRASHES.append(f"{what}: код {r.returncode} {(r.stderr or '').strip()[-200:]}")
        return None
    return json.loads(lines[-1])["result"]


def _isolated_try(spec, bkey, seed, dest_root):
    """Попытка создать задание и убедиться, что ошибка видна (создание и проверка — разные процессы)."""
    pcb = _isolated(f"exercise._try_board(json.loads({json.dumps(json.dumps(spec))}), "
                    f"curriculum.board({bkey!r}), random.Random({seed}), Path({str(dest_root)!r}))",
                    f"создание {spec['defects']} на {bkey}")
    if not pcb:
        return None
    res = _isolated(f"exercise.check({pcb!r}, record=False)", f"проверка {spec['defects']} на {bkey}")
    if res is None or any(r["fixed"] for r in res["defects"]):  # ошибка не проявилась — пробуем иначе
        shutil.rmtree(Path(pcb).parent, ignore_errors=True)
        return None
    return pcb


def _try_board(spec, b, rng, dest_root):
    src = demos_dir() / b["dir"]
    if not (src / b["pcb"]).exists():
        return None
    folder = dest_root / f"{spec['id']}-{b['key']}"
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(src, folder, ignore=lambda d, names: [n for n in names if n in SKIP_COPY])
    pcb = folder / b["pcb"]
    ref_drc = drc(pcb)
    board = load(pcb)
    ref = {"errors": ref_drc["errors"], "warnings": ref_drc["warnings"], "unconnected": unconnected(board)}
    board = load(pcb)
    recs = []
    for d in spec["defects"]:
        rec = REGISTRY[d].inject(board, rng, {})
        if rec is None:
            shutil.rmtree(folder, ignore_errors=True)
            return None
        rec["type"] = d
        recs.append(rec)
    save(board, pcb)
    meta = {"id": spec["id"], "module": spec["module"], "level": spec["level"], "board": b["key"],
            "pcb": b["pcb"], "defects": recs, "ref": ref, "created": time.strftime("%Y-%m-%d %H:%M")}
    write_meta(folder, meta)
    save_start(folder)
    (folder / "ЗАДАНИЕ.txt").write_text(task_text(meta), encoding="utf-8")
    return pcb


# --- текст задания ---------------------------------------------------------------

def task_text(meta, hint_level=0):
    lv = meta["level"]
    b = curriculum.board(meta["board"])
    lines = [f"Задание {meta['id']} · {curriculum.module_title(meta['module'])}",
             f"Уровень {lv}: {curriculum.LEVELS[lv]}",
             f"Плата: {b['about']} (файл {meta['pcb']})", ""]
    n = len(meta["defects"])
    if lv == 8:
        lines.append("На плате есть ошибки. Найдите и исправьте все.")
    else:
        lines.append(f"Ошибок на плате: {n}.")
    for i, r in enumerate(meta["defects"], 1):
        d = REGISTRY[r["type"]]
        if lv in (1, 2, 4):
            lines.append(f"  {i}. {d.title} (урок {d.lesson})")
        if lv == 1:
            lines.append("     " + fmt(d.hints[1], r))
    lines += ["", "Исправьте и нажмите «Практикум: проверить» в редакторе плат.",
              "Не получается — «Практикум: подсказка» (три ступени: намёк → где → как)."]
    return "\n".join(lines)


def _val(k, v):
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and k.startswith("pos"):
        return f"X={v[0]}, Y={v[1]}"
    if isinstance(v, list) and v and isinstance(v[0], str):
        return ", ".join(v)
    return v


def fmt(text, rec):
    vals = {k: _val(k, v) for k, v in rec.items()}
    vals.setdefault("pos", "?")
    try:
        return text.format(**vals)
    except (KeyError, IndexError):
        return text


# --- проверка --------------------------------------------------------------------

SNAP = "_praktikum_check"  # временное имя снимка в папке задания


@contextlib.contextmanager
def _target(board_path, snapshot):
    """Файл для проверки: сама плата или снимок из открытого редактора.

    Снимок кладётся в папку задания (там таблицы библиотек проекта) под временным именем
    вместе с копиями правил (.kicad_pro, .kicad_dru) и после проверки удаляется.
    """
    board_path = Path(board_path)
    if not snapshot:
        yield board_path
        return
    folder = board_path.resolve().parent
    name = f"{SNAP}_{os.getpid()}"  # свой у каждого процесса: проверки могут идти одновременно
    snap = folder / (name + ".kicad_pcb")
    try:
        shutil.copyfile(snapshot, snap)
        for ext in (".kicad_pro", ".kicad_dru"):
            rules = board_path.with_suffix(ext)
            if rules.exists():
                shutil.copyfile(rules, snap.with_suffix(ext))
        yield snap
    finally:
        for f in folder.glob(name + ".*"):
            with contextlib.suppress(OSError):
                f.unlink()


def check(board_path, record=True, snapshot=None, uuids=False):
    if read_meta(board_path) is None:
        return {"ok": False, "error": "Это не задание практикума (рядом с платой нет файла .praktikum)."}
    with _target(board_path, snapshot) as target:
        return _check(board_path, target, record, uuids)


def _check(board_path, target, record, want_uuids):
    meta = read_meta(board_path)
    d = drc(target)
    board = load(target)
    uuids = {f.GetReference(): f.m_Uuid.AsString() for f in board.GetFootprints()} if want_uuids else {}
    chk = {"drc": d, "ref": meta["ref"], "unconnected": unconnected(board)}
    results = []
    for r in meta["defects"]:
        defect = REGISTRY[r["type"]]
        try:
            fixed, detail = defect.verify(board, chk, r)
        except Exception as exc:  # проверка не должна падать из-за правок ученика
            fixed, detail = False, f"Не удалось проверить: {exc}"
        results.append({"type": r["type"], "title": defect.title, "lesson": defect.lesson,
                        "fixed": fixed, "detail": detail, "why": defect.why,
                        "engineering": defect.engineering})
    new_err = {t: n - meta["ref"]["errors"].get(t, 0) for t, n in d["errors"].items()
               if n > meta["ref"]["errors"].get(t, 0)}
    new_items = [i for i in d["items"] if i["severity"] == "error" and i["type"] in new_err][:15]
    passed = all(r["fixed"] for r in results) and not new_err and \
        chk["unconnected"] <= meta["ref"]["unconnected"]
    res = {"ok": True, "id": meta["id"], "level": meta["level"], "passed": passed, "defects": results, "uuids": uuids,
           "new_errors": new_err, "new_error_items": new_items, "unconnected": chk["unconnected"],
           "ref_unconnected": meta["ref"]["unconnected"], "meta": meta}
    if record:
        p = load_progress()
        e = p["exercises"].setdefault(meta["id"], {"attempts": 0, "hints": 0})
        e["attempts"] += 1
        e["path"] = str(Path(board_path).resolve())
        e["passed"] = e.get("passed", False) or passed
        e["fixed"] = sum(r["fixed"] for r in results)
        e["total"] = len(results)
        save_progress(p)
    return res


# --- подсказки -------------------------------------------------------------------

def hint(board_path, snapshot=None):
    """Следующая ступень подсказки для первой неисправленной ошибки (check — результат проверки)."""
    res = check(board_path, record=False, snapshot=snapshot, uuids=True)
    if not res.get("ok"):
        return res
    meta = res["meta"]
    p = load_progress()
    e = p["exercises"].setdefault(meta["id"], {"attempts": 0, "hints": 0})
    open_ = [i for i, r in enumerate(res["defects"]) if not r["fixed"]]
    if not open_:
        return {"ok": True, "text": "Все ошибки исправлены — подсказки не нужны.", "select": None, "check": res}
    i = open_[0]
    key = f"h{i}"
    lvl = min(3, e.get(key, 0) + 1)
    e[key] = lvl
    e["hints"] = e.get("hints", 0) + 1
    save_progress(p)
    r = meta["defects"][i]
    d = REGISTRY[r["type"]]
    shown = [fmt(d.hints[k], r) for k in range(lvl)]
    if meta["level"] in (3, 5, 6, 7, 8) and lvl >= 1:
        shown[0] = f"Тип ошибки: {d.title} (урок {d.lesson}). " + shown[0]
    loc = d.where(r) if lvl >= 2 else None
    if loc:  # плагин выделяет детали по идентификатору
        loc["uuids"] = [res["uuids"][ref] for ref in loc.get("refs") or [] if ref in res["uuids"]]
    return {"ok": True, "defect_no": i + 1, "level": lvl, "texts": shown, "select": loc, "check": res}


# --- сброс к начальному состоянию --------------------------------------------------

START = ".praktikum-start.zip"   # начальное состояние файлов, которые мог изменить ученик
SOLUTIONS = "решения"            # сюда перед сбросом откладывается исправленная плата
START_EXT = {".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_sch"}


def save_start(folder):
    folder = Path(folder)
    with zipfile.ZipFile(folder / START, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.iterdir()):
            if f.suffix in START_EXT and not f.name.startswith(SNAP):
                z.write(f, f.name)


def reset(board_path):
    """Вернуть задание к неисправленному состоянию (KiCad должен быть закрыт).

    Исправленная плата откладывается в папку «решения», зачёт остаётся, подсказки — с начала.
    """
    board_path = Path(board_path).resolve()
    folder, meta = board_path.parent, read_meta(board_path)
    if meta is None:
        return {"ok": False, "error": "Это не задание практикума (рядом с платой нет файла .praktikum)."}
    fresh = None
    if not (folder / START).exists():  # задание создано прежней версией: создаём его плату снова
        spec = next((x for x in curriculum.build() if x["id"] == meta["id"]), None)
        if spec is None:
            return {"ok": False, "error": f"Задания {meta['id']} нет в программе — начальное состояние неизвестно."}
        tmp = Path(tempfile.mkdtemp(prefix="praktikum_reset_"))
        pcb = generate(dict(spec, boards=[meta["board"]]), dest_root=tmp)
        if pcb is None:
            shutil.rmtree(tmp, ignore_errors=True)
            return {"ok": False, "error": "Не удалось создать плату задания заново. " + "; ".join(CRASHES[-1:])}
        fresh = pcb.parent
    kept = None
    if board_path.exists():
        kept = folder / SOLUTIONS / f"{time.strftime('%Y-%m-%d %H-%M-%S')} {board_path.name}"
        kept.parent.mkdir(exist_ok=True)
        shutil.copyfile(board_path, kept)
    if fresh:
        for name in (START, EX_FILE, "ЗАДАНИЕ.txt"):
            shutil.copyfile(fresh / name, folder / name)
        shutil.rmtree(fresh.parent, ignore_errors=True)
    with zipfile.ZipFile(folder / START) as z:
        names = set(z.namelist())
        z.extractall(folder)
    for f in folder.iterdir():  # например, правила, которых в начале не было
        if f.suffix == ".kicad_dru" and f.name not in names:
            f.unlink()
    p = load_progress()
    e = p["exercises"].get(meta["id"])
    if e:
        for k in [k for k in e if k == "hints" or (k[0] == "h" and k[1:].isdigit())]:
            e[k] = 0
        save_progress(p)
    return {"ok": True, "id": meta["id"], "path": str(board_path), "kept": str(kept) if kept else None,
            "regenerated": bool(fresh)}


# --- следующее задание -----------------------------------------------------------

def next_spec():
    p = load_progress()
    for spec in curriculum.build():
        e = p["exercises"].get(spec["id"])
        if not e or not e.get("passed"):
            return spec, e
    return None, None


def next_exercise():
    spec, e = next_spec()
    if spec is None:
        return {"ok": True, "done": True, "text": "Все задания практикума пройдены!"}
    if e and e.get("path") and Path(e["path"]).exists():
        return {"ok": True, "path": e["path"], "id": spec["id"], "reused": True}
    pcb = generate(spec)
    if pcb is None and CRASHES:  # сбой — не повод засчитывать задание
        return {"ok": False, "error": f"Не удалось создать задание {spec['id']}. Нажмите кнопку ещё раз. " + CRASHES[-1]}
    if pcb is None:
        p = load_progress()
        p["exercises"][spec["id"]] = {"passed": True, "skipped": "не удалось создать на доступных платах"}
        save_progress(p)
        return next_exercise()
    p = load_progress()
    p["exercises"].setdefault(spec["id"], {"attempts": 0, "hints": 0})["path"] = str(pcb)
    save_progress(p)
    return {"ok": True, "path": str(pcb), "id": spec["id"], "reused": False,
            "task": task_text(read_meta(pcb))}
