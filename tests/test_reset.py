"""Сброс задания к началу. Запуск Python-ом KiCad из папки практикума: tests/test_reset.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="praktikum_rs_"))
os.environ["PRAKTIKUM_WORKSPACE"] = str(TMP / "ws")
sys.path.insert(0, str(ROOT))
from praktikum import curriculum, exercise  # noqa: E402
from praktikum.paths import demos_dir  # noqa: E402

fails = []


def expect(name, cond, info=""):
    print(("ОК    " if cond else "СБОЙ  ") + name, "" if cond else info)
    if not cond:
        fails.append(name)


def fixed(pcb):
    r = exercise._isolated(f"exercise.check({str(pcb)!r}, record=False)", "проверка")
    return r and r["passed"]


try:
    spec = curriculum.build()[0]
    pcb = exercise.generate(spec)
    b = curriculum.board(exercise.read_meta(pcb)["board"])
    broken = pcb.read_bytes()
    pro = pcb.with_suffix(".kicad_pro")
    pro0 = pro.read_bytes()
    exercise.save_progress({"exercises": {spec["id"]: {"attempts": 3, "hints": 2, "h0": 2, "passed": True, "path": str(pcb)}}})

    def solve():
        shutil.copyfile(demos_dir() / b["dir"] / b["pcb"], pcb)
        pro.write_bytes(pro0 + b" ")
        pcb.with_suffix(".kicad_dru").write_text("(version 1)", encoding="utf-8")

    had_dru = pcb.with_suffix(".kicad_dru").exists()
    solve()
    good = pcb.read_bytes()
    expect("исправленная плата проходит проверку", fixed(pcb))
    r = exercise.reset(pcb)
    expect("сброс выполнен из начальной копии", r["ok"] and not r["regenerated"], r)
    expect("плата побайтно как в начале", pcb.read_bytes() == broken)
    expect("настройки проекта как в начале", pro.read_bytes() == pro0)
    expect("лишние правила убраны", had_dru or not pcb.with_suffix(".kicad_dru").exists())
    expect("исправленная плата отложена", Path(r["kept"]).read_bytes() == good)
    e = exercise.load_progress()["exercises"][spec["id"]]
    expect("зачёт остался, подсказки с начала", e["passed"] and e["attempts"] == 3 and not e["hints"] and not e["h0"], e)
    expect("ошибка снова на месте", fixed(pcb) is False)
    expect("сбросить можно повторно", exercise.reset(pcb)["ok"] and pcb.read_bytes() == broken)

    (pcb.parent / exercise.START).unlink()  # задание прежней версии практикума
    solve()
    r = exercise.reset(pcb)
    expect("старое задание создано заново", r["ok"] and r["regenerated"], r)
    expect("ошибка снова на месте (старое задание)", fixed(pcb) is False)
    expect("плата та же самая", pcb.read_bytes() == broken, "другая плата или место ошибки")
    expect("теперь есть начальная копия", (pcb.parent / exercise.START).exists())
    expect("чужая плата не трогается", not exercise.reset(TMP / "x.kicad_pcb")["ok"])
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("ИТОГ:", "всё прошло" if not fails else f"сбоев {len(fails)}: {fails}")
sys.exit(bool(fails))
