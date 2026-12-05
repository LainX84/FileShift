"""Strutture dati leggere condivise da core, CLI e GUI.

Tutte le classi usano ``slots=True`` per ridurre memoria e tempi di accesso:
con 50.000+ elementi ogni byte per istanza conta.
"""
from __future__ import annotations

import os
import sys
import unicodedata
from dataclasses import dataclass, field
from enum import IntEnum

from .i18n import N_, _

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
# File system case-insensitive di default su Windows e macOS.
CASE_INSENSITIVE_FS = IS_WINDOWS or IS_MAC

BATCH_MODES = ("rename", "copy", "move", "timestamps")
BATCH_MODE_LABELS = {
    "rename": N_("Rinomina sul posto"),
    "copy": N_("Copia con nuovo nome"),
    "move": N_("Sposta in cartella"),
    "timestamps": N_("Solo data/ora"),
}
ITEM_TYPES = ("files", "folders", "both")

# (modificato, accesso, creazione) in secondi epoch; None = non cambiare
Timestamps = tuple[float | None, float | None, float | None]


def norm_name(name: str) -> str:
    """Chiave di confronto per i nomi sul file system corrente.

    macOS salva i nomi in forma decomposta (NFD): normalizziamo sempre in NFC
    così "è" composto e decomposto vengono considerati uguali.
    """
    name = unicodedata.normalize("NFC", name)
    return name.casefold() if CASE_INSENSITIVE_FS else name


def norm_dir(path: str) -> str:
    path = os.path.normpath(unicodedata.normalize("NFC", path))
    return path.casefold() if CASE_INSENSITIVE_FS else path


class Status(IntEnum):
    """Stato di un elemento nell'anteprima."""

    UNCHANGED = 0   # nessuna modifica
    OK = 1          # pronto
    COLLISION = 2   # duplicato o destinazione occupata
    INVALID = 3     # nome non valido / errore regola per questo file
    ERROR = 4       # errore permessi / file non accessibile
    DONE = 5        # completato nell'ultimo batch
    FAILED = 6      # fallito durante l'esecuzione

    @property
    def label(self) -> str:
        return _(_STATUS_LABELS[self])


_STATUS_LABELS = {
    Status.UNCHANGED: N_("Invariato"),
    Status.OK: N_("OK"),
    Status.COLLISION: N_("Collisione"),
    Status.INVALID: N_("Non valido"),
    Status.ERROR: N_("Errore permessi"),
    Status.DONE: N_("Completato"),
    Status.FAILED: N_("Fallito"),
}
PROBLEM_STATUSES = frozenset({Status.COLLISION, Status.INVALID, Status.ERROR, Status.FAILED})


@dataclass(slots=True)
class FileItem:
    """Un file o una cartella nella lista di lavoro."""

    directory: str              # cartella che contiene l'elemento (percorso assoluto)
    name: str                   # nome attuale (con estensione)
    size: int = 0
    mtime: float = 0.0
    ctime: float = 0.0          # data di creazione (se disponibile) altrimenti ctime
    atime: float = 0.0
    is_dir: bool = False
    root: str = ""              # cartella di scansione da cui proviene
    enabled: bool = True        # checkbox nella tabella
    new_name: str = ""          # nome proposto dalla catena
    target_dir: str = ""        # cartella di destinazione ("" = stessa cartella)
    ts_new: Timestamps | None = None   # nuovi timestamp proposti
    status: Status = Status.UNCHANGED
    message: str = ""
    meta: dict | None = None    # cache metadati (caricati su richiesta)

    @property
    def path(self) -> str:
        return os.path.join(self.directory, self.name)

    @property
    def dest_dir(self) -> str:
        return self.target_dir or self.directory

    @property
    def new_path(self) -> str:
        return os.path.join(self.dest_dir, self.new_name or self.name)

    @property
    def changed(self) -> bool:
        return bool(self.new_name) and self.new_name != self.name


@dataclass(slots=True)
class Operation:
    """Operazione logica su un elemento (una per file/cartella)."""

    mode: str                   # rename | copy | move | timestamps
    src_dir: str
    src_name: str
    dst_dir: str
    dst_name: str
    is_dir: bool = False
    times: Timestamps | None = None

    @property
    def src(self) -> str:
        return os.path.join(self.src_dir, self.src_name)

    @property
    def dst(self) -> str:
        return os.path.join(self.dst_dir, self.dst_name)

    @property
    def moves(self) -> bool:
        """True se il file lascia la posizione originale (rename/move)."""
        return self.mode in ("rename", "move") and (
            self.src_dir != self.dst_dir or self.src_name != self.dst_name)


@dataclass(slots=True)
class ExecutionResult:
    total: int = 0
    done: int = 0
    cancelled: bool = False
    errors: list[tuple[str, str]] = field(default_factory=list)   # (percorso, messaggio)
    completed: list[Operation] = field(default_factory=list)
    # mappa percorso_prima -> percorso_dopo (per aggiornare la lista nella GUI)
    moved: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    log_path: str | None = None


@dataclass(slots=True)
class ScanOptions:
    recursive: bool = True
    extensions: tuple[str, ...] = ()        # ("jpg", "png"); vuoto = tutte
    include_pattern: str = ""               # glob, es. "IMG_*;*.webp"
    exclude_pattern: str = ""               # glob, es. "*.tmp;Thumbs.db"
    include_hidden: bool = False
    follow_symlinks: bool = False
    item_types: str = "files"               # files | folders | both


def split_name(name: str, is_dir: bool = False) -> tuple[str, str]:
    """Divide ``nome.ext`` in (``nome``, ``ext``) senza il punto.

    Le cartelle e i file nascosti tipo ``.bashrc`` non hanno estensione.
    """
    if is_dir:
        return name, ""
    dot = name.rfind(".")
    if dot <= 0:
        return name, ""
    return name[:dot], name[dot + 1:]


def join_name(stem: str, ext: str) -> str:
    return f"{stem}.{ext}" if ext else stem


def path_depth(path: str) -> int:
    return len([p for p in os.path.normpath(path).split(os.sep) if p])
