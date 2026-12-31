"""Командная строка практикума (запускать Python из KiCad 10).

  python -m praktikum check <плата.kicad_pcb> [снимок]   проверить задание → JSON + HTML-отчёт
  python -m praktikum hint  <плата.kicad_pcb> [снимок]   следующая ступень подсказки → JSON
      [снимок] — файл с содержимым платы из открытого редактора (без сохранения)
  (для проектов уроков курса — urok-0-4, blinky555 и др., см. lessons.PROJECTS — проверка уроков)
  python -m praktikum lessontask <плата>        что сделать в текущем уроке → JSON
  python -m praktikum reset <плата.kicad_pcb>   вернуть задание к началу (KiCad закрыт)
  python -m praktikum next                      следующее задание программы → JSON
  python -m praktikum status                    страница прогресса → путь к HTML
  python -m praktikum doctor                    проверить установку
  python -m praktikum selftest [N]              самопроверка генератора на N заданиях
"""
import json
import sys


def _out(obj):
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, default=str))


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    snapshot = args[1] if len(args) > 1 else None
    if cmd in ("check", "hint", "lessontask") and args:
        from pathlib import Path
        from . import lessons
        if not (Path(args[0]).resolve().parent / ".praktikum").exists() and lessons.is_lesson_project(args[0]):
            from . import lessons_report
            if cmd == "lessontask":
                _out({"ok": True, "text": lessons_report.task_text(args[0])})
                return 0
            res = lessons.check(args[0], snapshot=snapshot)
            if res.get("ok"):
                res["report"] = str(lessons_report.render(res))
                if cmd == "hint":
                    h = lessons.hint(res)
                    h["report"] = res["report"]
                    res = h
            _out(res)
            return 0
    from . import exercise, report
    if cmd == "check":
        res = exercise.check(args[0], snapshot=snapshot)
        if res.get("ok"):
            res["report"] = str(report.render(res))
            res.pop("meta", None)
            res.pop("uuids", None)
        _out(res)
    elif cmd == "hint":
        h = exercise.hint(args[0], snapshot=snapshot)
        res = h.pop("check", None)
        if res:
            h["report"] = str(report.render(res))
        _out(h)
    elif cmd == "reset":
        _out(exercise.reset(args[0]))
    elif cmd == "next":
        _out(exercise.next_exercise())
    elif cmd == "status":
        _out({"ok": True, "report": str(report.render_status())})
    elif cmd == "doctor":
        from . import doctor
        _out(doctor.run())
    elif cmd == "selftest":
        from . import selftest
        _out(selftest.run(int(args[0]) if args else 10))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
