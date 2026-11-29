"""Прогресс ученика (progress.json в рабочей папке). Без pcbnew: нужен и проверке уроков."""
import json

from .paths import workspace


def progress_path():
    return workspace() / "progress.json"


def load_progress():
    try:
        return json.loads(progress_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"exercises": {}}


def save_progress(p):
    progress_path().write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
