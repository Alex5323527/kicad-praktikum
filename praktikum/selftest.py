"""Самопроверка: ошибка видна в испорченной плате и не видна в восстановленном эталоне.

Для каждого типа ошибки и каждой эталонной платы (до max_tier) создаётся задание
с одной ошибкой во временной папке. Затем:
  1) проверка испорченной платы → ошибка НЕ исправлена (иначе генератор бесполезен);
  2) плата заменяется эталоном → ошибка исправлена и задание пройдено
     (иначе проверка ругается на правильную плату).

Каждый случай — в отдельном процессе: привязки pcbnew нестабильны после многих
загрузок/сохранений плат в одном процессе (access violation в KiCad 10.0.4).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import curriculum
from .defects import REGISTRY


def one(dtype, bkey, seed, root):
    """Один случай самотеста (вызывается в отдельном процессе)."""
    from .exercise import CRASHES, _isolated, generate
    from .paths import demos_dir
    os.environ["PRAKTIKUM_WORKSPACE"] = str(Path(root) / "ws")
    spec = {"id": f"T{seed}", "module": "test", "level": 2, "defects": [dtype], "boards": [bkey], "seed": seed}
    pcb = generate(spec, dest_root=Path(root) / "ex")
    if pcb is None:
        return {"defect": dtype, "board": bkey, "result": "СБОЙ" if CRASHES else "неприменимо",
                "broken": "; ".join(CRASHES[-1:])}
    chk = f"exercise.check({str(pcb)!r}, record=False)"
    broken = _isolated(chk, "проверка испорченной")
    b = curriculum.board(bkey)
    shutil.copy2(demos_dir() / b["dir"] / b["pcb"], pcb)
    fixed = _isolated(chk, "проверка эталона")
    if broken is None or fixed is None:
        return {"defect": dtype, "board": bkey, "result": "СБОЙ", "broken": CRASHES[-1]}
    ok = (not broken["defects"][0]["fixed"]) and fixed["defects"][0]["fixed"] and fixed["passed"]
    return {"defect": dtype, "board": bkey, "result": "OK" if ok else "СБОЙ",
            "broken": broken["defects"][0]["detail"], "restored": fixed["defects"][0]["detail"],
            "restored_new_errors": fixed["new_errors"]}


def run(limit=100, max_tier=2, verbose=False, only=None, min_tier=1):
    tmp = Path(tempfile.mkdtemp(prefix="praktikum_selftest_"))
    rows = []
    n = 0
    for dtype in REGISTRY:
        if only and dtype not in only:
            continue
        for b in curriculum.BOARDS:
            if not (min_tier <= b["tier"] <= max_tier) or n >= limit:
                continue
            n += 1
            code = ("import json,sys; sys.stdout.reconfigure(encoding='utf-8'); from praktikum import selftest; "
                    f"print(json.dumps(selftest.one({dtype!r},{b['key']!r},{1000 + n},{str(tmp)!r}),ensure_ascii=False))")
            r = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parent.parent),
                               capture_output=True, text=True, encoding="utf-8", timeout=1200)
            lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
            row = json.loads(lines[-1]) if lines else {"defect": dtype, "board": b["key"], "result": "СБОЙ",
                                                       "broken": "процесс упал: " + (r.stderr or "")[-300:]}
            if verbose:
                print(row["result"], dtype, b["key"], row.get("broken", ""), "|", row.get("restored", ""),
                      row.get("restored_new_errors", ""), flush=True)
            rows.append(row)
    shutil.rmtree(tmp, ignore_errors=True)
    bad = [r for r in rows if r["result"] == "СБОЙ"]
    return {"ok": not bad, "total": len(rows), "ok_count": sum(r["result"] == "OK" for r in rows),
            "not_applicable": sum(r["result"] == "неприменимо" for r in rows), "rows": rows}
