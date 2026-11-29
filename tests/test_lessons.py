"""Самопроверка автопроверки уроков (Python из KiCad 10: генератору нужен pcbnew).

  python tests/test_lessons.py

Строит эталонные проекты уроков и варианты с заложенными ошибками (tests/lesson_fixtures.py)
и сверяет: правильный проект засчитан, у неправильного не засчитан именно нужный урок
и провален именно нужный критерий. Каждый проект строится в отдельном процессе (pcbnew).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PRAKTIKUM_WORKSPACE", tempfile.mkdtemp(prefix="praktikum_ws_"))
from praktikum import lessons  # noqa: E402

# (проект, вариант, {урок: зачтён?}, [(урок, начало текста критерия, ожидаемый ok)])
CASES = [
    ("urok-0-4", "ok", {"0.4": True}, [("0.4", "R1 = 470 Ом в схеме", False)]),
    ("urok-0-4", "thin", {"0.4": False}, [("0.4", "Дорожки не тоньше", False)]),
    ("urok-0-4", "nozone", {"0.4": False}, [("0.4", "Полигон GND", False)]),
    ("urok-0-4", "open", {"0.4": False}, [("0.4", "Неразведённых", False)]),
    ("urok-0-4", "b", {"0.4": True}, [("0.4", "Два крепёжных", True), ("0.4", "R1 = 470 Ом на плате", True)]),
    ("blinky555", "ok", {k: True for k in "2345678"}, []),
    ("blinky555", "sch", {"2": True, "3": True, "4": False}, [("5", "C3", None)]),
    ("blinky555", "farcap", {"4": True, "5": False, "6": True}, [("5", "C3", False)]),
    ("blinky555", "cut", {"5": True, "7": False}, [("7", "Земля на B.Cu одним куском", False)]),
]


def build(project, variant, dest):
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "lesson_fixtures.py"), project, str(dest), variant],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = [ln for ln in r.stdout.splitlines() if ln.strip()]
    if r.returncode or not out:
        raise RuntimeError(f"не построен {project}/{variant}: {r.stderr[-400:]}")
    return Path(out[-1]).with_suffix(".kicad_pcb")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="praktikum_lessons_"))
    fails = 0
    for project, variant, want, crit in CASES:
        pcb = build(project, variant, tmp / f"{project}_{variant}")
        res = lessons.check(pcb, record=False)
        got = {L["lesson"]: L for L in res["lessons"]}
        errs = [f"урок {k}: зачтён={got[k]['passed']}, ждали {v}" for k, v in want.items() if got[k]["passed"] != v]
        for les, start, ok in crit:
            c = next((c for t in got[les]["tasks"] for c in t["checks"] if c["text"].startswith(start)), None)
            if c is None or c["ok"] != ok:
                errs.append(f"урок {les} «{start}»: {c and c['ok']} ({c and c['detail']}), ждали {ok}")
        print(("OK  " if not errs else "СБОЙ") + f" {project}/{variant}" + ("" if not errs else ": " + "; ".join(errs)))
        fails += bool(errs)
    print("ВСЕ ПРОВЕРКИ УРОКОВ ПРОШЛИ" if not fails else f"сбоев: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
