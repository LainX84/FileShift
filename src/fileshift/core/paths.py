"""Cartelle del programma: installazione, portable e dati dell'utente.

* **Installata**: impostazioni, log e lingue aggiuntive nella cartella dati
  dell'utente (``%APPDATA%\\FileShift``, ``~/Library/Application Support/FileShift``,
  ``~/.local/share/fileshift``).
* **Portable**: se accanto all'eseguibile c'è ``portable.txt`` tutto finisce in
  ``data/`` nella stessa cartella e nulla viene scritto altrove.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .. import __app_name__

PORTABLE_MARKERS = ("portable.txt", "FileShift.portable")


# --------------------------------------------------------------------------- #
#  Cartelle dati (installata vs portable)                                      #
# --------------------------------------------------------------------------- #
def app_base_dir() -> Path:
    """Cartella dell'eseguibile (build) o del progetto (sorgenti)."""
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        exe = Path(sys.executable).resolve()
        for parent in exe.parents:          # macOS: .../FileShift.app/Contents/MacOS/
            if parent.suffix == ".app":
                return parent.parent
        return exe.parent
    return Path(__file__).resolve().parents[3]


def is_portable() -> bool:
    if os.environ.get("FILESHIFT_PORTABLE"):
        return True
    base = app_base_dir()
    return any((base / m).exists() for m in PORTABLE_MARKERS)


def data_dir() -> Path:
    override = os.environ.get("FILESHIFT_DATA_DIR")
    if override:
        path = Path(override)
    elif is_portable():
        path = app_base_dir() / "data"
    elif sys.platform.startswith("win"):
        path = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / __app_name__
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / __app_name__
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        path = Path(base) / "fileshift"
    path.mkdir(parents=True, exist_ok=True)
    return path


