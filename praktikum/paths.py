"""Где лежат KiCad, kicad-cli, демо-платы и рабочая папка ученика."""
import os
import sys
from pathlib import Path

KICAD_MAJOR = "10.0"


def kicad_bin() -> Path:
    """Папка bin установки KiCad 10.

    Порядок: переменная PRAKTIKUM_KICAD_BIN → папка интерпретатора, если он из
    KiCad → стандартные места установки Windows/Linux/macOS.
    """
    env = os.environ.get("PRAKTIKUM_KICAD_BIN")
    if env and (Path(env) / _cli_name()).exists():
        return Path(env)
    here = Path(sys.executable).resolve().parent
    if (here / _cli_name()).exists():
        return here
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / KICAD_MAJOR / "bin",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "KiCad" / KICAD_MAJOR / "bin",
        Path("/usr/bin"),
        Path("/Applications/KiCad/KiCad.app/Contents/MacOS"),
    ]
    for c in candidates:
        if (c / _cli_name()).exists():
            return c
    raise FileNotFoundError("не найден KiCad 10 (kicad-cli). Задайте PRAKTIKUM_KICAD_BIN")


def _cli_name() -> str:
    return "kicad-cli.exe" if os.name == "nt" else "kicad-cli"


def kicad_cli() -> Path:
    return kicad_bin() / _cli_name()


def share_dir() -> Path:
    b = kicad_bin()
    for c in (b.parent / "share" / "kicad", Path("/usr/share/kicad"),
              b.parent / "SharedSupport"):
        if (c / "demos").is_dir():
            return c
    raise FileNotFoundError("не найдена папка share/kicad с демо-проектами")


def demos_dir() -> Path:
    return share_dir() / "demos"


def footprints_dir() -> Path:
    return share_dir() / "footprints"


def documents_dir() -> Path:
    """Папка «Документы» (на Windows — через систему: она может быть в OneDrive)."""
    if os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)  # CSIDL_PERSONAL
            if buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def plugin_dir() -> Path:
    return documents_dir() / "KiCad" / KICAD_MAJOR / "plugins" / "praktikum"


def workspace() -> Path:
    """Рабочая папка ученика: задания, прогресс, отчёты."""
    env = os.environ.get("PRAKTIKUM_WORKSPACE")
    p = Path(env) if env else documents_dir() / "KiCad-Praktikum"
    p.mkdir(parents=True, exist_ok=True)
    return p
