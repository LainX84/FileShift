"""Scansione veloce e non bloccante delle cartelle con ``os.scandir()``.

La scansione è iterativa (nessuna ricorsione Python, nessun limite di profondità),
usa i dati di ``DirEntry.stat()`` già in cache su Windows e può essere annullata.
Pensata per girare in un worker thread: comunica solo tramite callback.
"""
from __future__ import annotations

import fnmatch
import os
import re
import stat as _stat
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from .models import FileItem, ScanOptions, norm_name


def birth_time(st: os.stat_result) -> float:
    """Data di creazione se il sistema la fornisce (Windows/macOS), altrimenti ctime."""
    return getattr(st, "st_birthtime", None) or st.st_ctime


def _item(directory: str, name: str, st: os.stat_result, is_dir: bool, root: str) -> FileItem:
    return FileItem(directory, name, 0 if is_dir else st.st_size, st.st_mtime, birth_time(st),
                    st.st_atime, is_dir, root)

ProgressCb = Callable[[int, str], None]      # (file trovati, cartella corrente)
CancelCb = Callable[[], bool]


@dataclass(slots=True)
class ScanResult:
    items: list[FileItem] = field(default_factory=list)
    # Per ogni cartella visitata: insieme normalizzato di TUTTE le voci presenti
    # su disco (anche quelle filtrate). Serve al controllo collisioni.
    dir_entries: dict[str, set[str]] = field(default_factory=dict)
    errors: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False


def _compile_globs(patterns: str) -> re.Pattern | None:
    parts = [p.strip() for p in re.split(r"[;,]", patterns or "") if p.strip()]
    if not parts:
        return None
    flags = re.IGNORECASE
    return re.compile("|".join(f"(?:{fnmatch.translate(p)})" for p in parts), flags)


def _is_hidden(entry: os.DirEntry) -> bool:
    if entry.name.startswith("."):
        return True
    if sys.platform.startswith("win"):
        try:
            attrs = entry.stat(follow_symlinks=False).st_file_attributes  # type: ignore[attr-defined]
            return bool(attrs & _stat.FILE_ATTRIBUTE_HIDDEN)
        except (OSError, AttributeError):
            return False
    return False


def list_dir_entries(directory: str) -> set[str]:
    """Insieme normalizzato delle voci presenti in ``directory``."""
    try:
        with os.scandir(directory) as it:
            return {norm_name(e.name) for e in it}
    except OSError:
        return set()


def scan(
    roots: Iterable[str],
    options: ScanOptions | None = None,
    progress: ProgressCb | None = None,
    cancel: CancelCb | None = None,
    known_paths: set[str] | None = None,
    progress_every: int = 2000,
) -> ScanResult:
    """Scansiona cartelle e/o file e restituisce i ``FileItem`` trovati.

    ``roots`` può contenere sia cartelle sia singoli file.
    ``known_paths`` evita duplicati quando si aggiungono più volte le stesse cartelle.
    """
    opts = options or ScanOptions()
    want_files = opts.item_types in ("files", "both")
    want_dirs = opts.item_types in ("folders", "both")
    exts = {e.lower().lstrip(".") for e in opts.extensions if e.strip()}
    include_re = _compile_globs(opts.include_pattern)
    exclude_re = _compile_globs(opts.exclude_pattern)
    known = known_paths if known_paths is not None else set()
    result = ScanResult()
    items = result.items
    append = items.append
    count = 0

    def accept(name: str, is_dir: bool = False) -> bool:
        if exts and not is_dir:
            dot = name.rfind(".")
            if dot <= 0 or name[dot + 1:].lower() not in exts:
                return False
        if include_re is not None and not include_re.match(name):
            return False
        if exclude_re is not None and exclude_re.match(name):
            return False
        return True

    stack: list[tuple[str, str]] = []        # (cartella, radice di scansione)
    for root in roots:
        root = os.path.abspath(root)
        if os.path.isdir(root):
            stack.append((root, root))
        elif os.path.isfile(root):
            d, n = os.path.split(root)
            if root not in known:
                try:
                    st = os.stat(root)
                    append(_item(d, n, st, False, d))
                    known.add(root)
                    count += 1
                except OSError as exc:
                    result.errors.append((root, str(exc)))
            if d not in result.dir_entries:
                result.dir_entries[d] = list_dir_entries(d)

    visited: set[str] = set()
    while stack:
        if cancel is not None and cancel():
            result.cancelled = True
            break
        directory, root = stack.pop()
        real = os.path.realpath(directory) if opts.follow_symlinks else directory
        if real in visited:          # evita loop con i symlink
            continue
        visited.add(real)
        entries_here: set[str] = set()
        subdirs: list[tuple[str, str]] = []
        try:
            with os.scandir(directory) as it:
                for entry in it:
                    name = entry.name
                    entries_here.add(norm_name(name))
                    try:
                        is_dir = entry.is_dir(follow_symlinks=opts.follow_symlinks)
                    except OSError:
                        continue
                    if not opts.include_hidden and _is_hidden(entry):
                        continue
                    if is_dir:
                        if opts.recursive:
                            subdirs.append((entry.path, root))
                        if not want_dirs:
                            continue
                    elif not want_files or not entry.is_file(follow_symlinks=opts.follow_symlinks):
                        continue
                    if not accept(name, is_dir):
                        continue
                    full = entry.path
                    if full in known:
                        continue
                    try:
                        st = entry.stat(follow_symlinks=opts.follow_symlinks)
                        append(_item(directory, name, st, is_dir, root))
                    except OSError as exc:
                        result.errors.append((full, str(exc)))
                        continue
                    known.add(full)
                    count += 1
                    if progress is not None and count % progress_every == 0:
                        progress(count, directory)
                        if cancel is not None and cancel():
                            result.cancelled = True
                            break
        except OSError as exc:
            result.errors.append((directory, str(exc)))
            continue
        result.dir_entries[directory] = entries_here
        if result.cancelled:
            break
        # ordine naturale di visita: ordine alfabetico delle sottocartelle
        subdirs.sort(key=lambda x: x[0].casefold(), reverse=True)
        stack.extend(subdirs)

    if progress is not None:
        progress(count, "")
    return result


_NUM_RE = re.compile(r"(\d+)")


def natural_key(text: str) -> tuple:
    """Chiave di ordinamento "naturale": file2 < file10."""
    return tuple(int(t) if t.isdigit() else t.casefold() for t in _NUM_RE.split(text))


def sort_items(items: list[FileItem]) -> None:
    """Ordina in-place per cartella e poi per nome naturale."""
    items.sort(key=lambda it: (natural_key(it.directory), natural_key(it.name)))


def refresh_item(item: FileItem) -> bool:
    """Rilegge dimensione e date dal disco; False se l'elemento non esiste più."""
    try:
        st = os.stat(item.path)
    except OSError:
        return False
    item.size = 0 if item.is_dir else st.st_size
    item.mtime, item.ctime, item.atime = st.st_mtime, birth_time(st), st.st_atime
    return True
