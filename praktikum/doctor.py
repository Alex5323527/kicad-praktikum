"""Проверка установки: KiCad 10, kicad-cli, демо-платы, рабочая папка, IPC API, плагин."""
import json
import os
import sys
from pathlib import Path

from . import curriculum
from .paths import demos_dir, kicad_cli, plugin_dir, workspace


def run():
    out = {"python": sys.executable, "checks": []}

    def add(name, ok, detail=""):
        out["checks"].append({"check": name, "ok": bool(ok), "detail": str(detail)})

    try:
        from . import kicad
        add("pcbnew (Python KiCad)", True, kicad.version())
    except Exception as exc:
        add("pcbnew (Python KiCad)", False, f"{exc} — запускайте Python из папки bin KiCad 10")
    try:
        add("kicad-cli", kicad_cli().exists(), kicad_cli())
    except Exception as exc:
        add("kicad-cli", False, exc)
    try:
        missing = [b["key"] for b in curriculum.BOARDS if not (demos_dir() / b["dir"] / b["pcb"]).exists()]
        add("демо-платы KiCad", not missing, "все на месте" if not missing else f"нет: {missing}")
    except Exception as exc:
        add("демо-платы KiCad", False, exc)
    add("рабочая папка", workspace().exists(), workspace())
    appdata = os.environ.get("APPDATA")
    cfg = Path(appdata) / "kicad" / "10.0" / "kicad_common.json" if appdata else \
        Path.home() / ".config" / "kicad" / "10.0" / "kicad_common.json"
    try:
        api = json.loads(cfg.read_text(encoding="utf-8")).get("api", {})
        add("IPC API включён", api.get("enable_server"), "Настройки → Настройки… → Плагины → Включить API KiCad (Preferences → Preferences… → Plugins → Enable KiCad API)")
    except Exception as exc:
        add("IPC API включён", False, exc)
    plug = plugin_dir()
    add("плагин установлен", (plug / "plugin.json").exists() and (plug / "config.json").exists(), plug)
    out["ok"] = all(c["ok"] for c in out["checks"])
    return out
