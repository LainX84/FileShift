"""Operazioni sul file system: percorsi lunghi, copia/spostamento, timestamp."""
from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime

from .i18n import _
from .models import IS_MAC, IS_WINDOWS


def long_path(path: str) -> str:
    r"""Su Windows aggiunge il prefisso ``\\?\`` ai percorsi oltre MAX_PATH."""
    if not IS_WINDOWS or len(path) < 240 or path.startswith("\\\\?\\"):
        return path
    path = os.path.abspath(path)
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def exists(path: str) -> bool:
    return os.path.lexists(long_path(path))


def same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(long_path(a), long_path(b))
    except OSError:
        return False


def rename(src: str, dst: str) -> None:
    """Rinomina/sposta senza mai sovrascrivere (anche tra dischi diversi)."""
    if exists(dst) and not same_file(src, dst):
        raise FileExistsError(_("Esiste già: {name}").format(name=os.path.basename(dst)))
    try:
        os.rename(long_path(src), long_path(dst))
    except OSError as exc:
        if getattr(exc, "errno", None) == 18 or getattr(exc, "winerror", None) == 17:
            # dischi diversi: copia + eliminazione
            if os.path.isdir(long_path(src)):
                shutil.copytree(long_path(src), long_path(dst), copy_function=shutil.copy2)
                shutil.rmtree(long_path(src))
            else:
                shutil.copy2(long_path(src), long_path(dst))
                os.remove(long_path(src))
        else:
            raise


def copy(src: str, dst: str) -> None:
    if exists(dst):
        raise FileExistsError(_("Esiste già: {name}").format(name=os.path.basename(dst)))
    if os.path.isdir(long_path(src)):
        shutil.copytree(long_path(src), long_path(dst), copy_function=shutil.copy2)
    else:
        shutil.copy2(long_path(src), long_path(dst))


def remove(path: str) -> None:
    if os.path.isdir(long_path(path)) and not os.path.islink(path):
        shutil.rmtree(long_path(path))
    else:
        os.remove(long_path(path))


def makedirs(path: str) -> list[str]:
    """Crea le cartelle mancanti; restituisce quelle create (dalla più esterna)."""
    created = []
    p = os.path.abspath(path)
    missing = []
    while p and not os.path.isdir(long_path(p)):
        missing.append(p)
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    for d in reversed(missing):
        os.mkdir(long_path(d))
        created.append(d)
    return created


# --------------------------------------------------------------------------- #
#  Timestamp                                                                   #
# --------------------------------------------------------------------------- #
def creation_time_supported() -> bool:
    return IS_WINDOWS or (IS_MAC and shutil.which("SetFile") is not None)


def get_times(path: str) -> tuple[float, float, float]:
    """(modifica, accesso, creazione)."""
    st = os.stat(long_path(path))
    created = getattr(st, "st_birthtime", None) or st.st_ctime
    return st.st_mtime, st.st_atime, created


def _win_set_creation(path: str, ts: float) -> None:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    FILE_WRITE_ATTRIBUTES = 0x100
    OPEN_EXISTING = 3
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000          # necessario per le cartelle
    share = 0x1 | 0x2 | 0x4
    handle = kernel32.CreateFileW(long_path(path), FILE_WRITE_ATTRIBUTES, share, None,
                                  OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        value = int(ts * 10_000_000) + 116444736000000000
        ft = wintypes.FILETIME(value & 0xFFFFFFFF, value >> 32)
        if not kernel32.SetFileTime(handle, ctypes.byref(ft), None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(handle)


def set_times(path: str, modified: float | None = None, accessed: float | None = None,
              created: float | None = None) -> str | None:
    """Imposta i timestamp. Restituisce un avviso se la creazione non è supportata."""
    warning = None
    if created is not None:
        if IS_WINDOWS:
            _win_set_creation(path, created)
        elif IS_MAC and shutil.which("SetFile"):
            stamp = datetime.fromtimestamp(created).strftime("%m/%d/%Y %H:%M:%S")
            subprocess.run(["SetFile", "-d", stamp, path], check=True, capture_output=True)
        else:
            warning = _("La data di creazione non è modificabile su questo sistema")
    if modified is not None or accessed is not None:
        cur_m, cur_a, _created = get_times(path)
        os.utime(long_path(path), (accessed if accessed is not None else cur_a,
                                   modified if modified is not None else cur_m))
    return warning
