"""Validazione, controllo collisioni ed esecuzione sicura del batch.

Pipeline:

1. ``analyze()`` -> per ogni elemento: nuovo nome, cartella di destinazione e
   stato (OK / Collisione / Non valido / Errore permessi / Invariato);
2. ``build_operations()`` -> lista di :class:`Operation`;
3. ``execute()`` -> esegue in sicurezza:

   * **Rename/Move**: elaborazione per livelli dal più profondo al più esterno
     (le cartelle annidate vengono rinominate dal basso verso l'alto); catene
     (a→b, b→c), scambi (a↔b) e cambi di sole maiuscole passano per un nome
     temporaneo solo quando serve;
   * **Copy**: copia (con metadati) verso il nuovo nome/cartella;
   * **Timestamps**: imposta solo le date.

   Non sovrascrive mai file esistenti. Ogni operazione fisica viene scritta
   subito nel journal di rollback.
"""
from __future__ import annotations

import os
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from . import fsutil
from .i18n import N_, _
from .models import (
    IS_WINDOWS,
    ExecutionResult,
    FileItem,
    Operation,
    Status,
    Timestamps,
    join_name,
    norm_dir,
    norm_name,
    path_depth,
    split_name,
)
from .scanner import list_dir_entries, refresh_item

MAX_NAME_LEN = 255

_WIN_INVALID = set('<>:"/\\|?*') | {chr(c) for c in range(32)}
_WIN_RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {
    f"lpt{i}" for i in range(1, 10)}


def validate_name(name: str, windows: bool = IS_WINDOWS) -> str | None:
    """Messaggio d'errore se ``name`` non è un nome valido, altrimenti ``None``."""
    if not name or not name.strip():
        return _("Il nome è vuoto")
    if name in (".", ".."):
        return _("Nome riservato")
    if len(name) > MAX_NAME_LEN:
        return _("Nome troppo lungo ({n} > {max} caratteri)").format(n=len(name), max=MAX_NAME_LEN)
    if len(name.encode("utf-8", "surrogatepass")) > MAX_NAME_LEN and not windows:
        return _("Nome troppo lungo in UTF-8 ({n} > {max} byte)").format(
            n=len(name.encode("utf-8")), max=MAX_NAME_LEN)
    if "/" in name or "\0" in name:
        return _("Contiene caratteri non ammessi ( / )")
    if windows:
        bad = sorted({c for c in name if c in _WIN_INVALID})
        if bad:
            shown = " ".join(repr(c)[1:-1] if ord(c) < 32 else c for c in bad)
            return _("Caratteri non ammessi su Windows: {chars}").format(chars=shown)
        if name[-1] in " .":
            return _("Su Windows il nome non può finire con spazio o punto")
        if split_name(name)[0].split(".")[0].lower() in _WIN_RESERVED:
            return _("Nome riservato da Windows (CON, NUL, COM1...)")
    return None


@dataclass(slots=True)
class AnalysisStats:
    total: int = 0
    to_rename: int = 0          # elementi con stato OK (qualsiasi operazione)
    unchanged: int = 0
    collisions: int = 0
    invalid: int = 0
    errors: int = 0
    timestamps: int = 0         # elementi OK con nuove date

    @property
    def problems(self) -> int:
        return self.collisions + self.invalid + self.errors


def target_directory(item: FileItem, mode: str, dest: str, keep_structure: bool) -> str:
    if mode not in ("copy", "move") or not dest:
        return ""
    dest = os.path.abspath(dest)
    if keep_structure and item.root:
        rel = os.path.relpath(item.directory, item.root)
        return os.path.normpath(os.path.join(dest, rel)) if rel != "." else dest
    return dest


def _unique_variant(name: str, taken: set[str], is_dir: bool) -> str:
    stem, ext = split_name(name, is_dir)
    n = 2
    while True:
        candidate = join_name(f"{stem} ({n})", ext)
        if norm_name(candidate) not in taken:
            return candidate
        n += 1


def analyze(
    items: list[FileItem],
    new_names: list[str] | None = None,
    dir_entries: dict[str, set[str]] | None = None,
    collision_mode: str = "skip",          # "skip" | "suffix"
    check_permissions: bool = True,
    windows: bool = IS_WINDOWS,
    mode: str = "rename",
    dest_dir: str = "",
    keep_structure: bool = False,
    timestamps: list[Timestamps | None] | None = None,
    item_errors: dict[int, str] | None = None,
) -> AnalysisStats:
    """Calcola stato, messaggio e destinazione di ogni elemento."""
    if new_names is not None:
        if len(new_names) != len(items):
            raise ValueError("new_names e items hanno lunghezze diverse")
        for it, nn in zip(items, new_names, strict=True):
            it.new_name = nn
    if timestamps is not None:
        for it, ts in zip(items, timestamps, strict=True):
            it.ts_new = ts if ts and any(v is not None for v in ts) else None
    errors = item_errors or {}
    cache = dir_entries if dir_entries is not None else {}
    stats = AnalysisStats(total=len(items))
    writable: dict[str, bool] = {}

    def can_write(directory: str) -> bool:
        ok = writable.get(directory)
        if ok is None:
            probe = directory
            while probe and not os.path.isdir(probe):     # cartella da creare
                parent = os.path.dirname(probe)
                if parent == probe:
                    break
                probe = parent
            ok = writable[directory] = os.access(probe, os.W_OK)
        return ok

    pending: list[FileItem] = []           # operazioni su file (rename/copy/move)
    for idx, it in enumerate(items):
        it.message = ""
        it.target_dir = target_directory(it, mode, dest_dir, keep_structure)
        if not it.enabled:
            it.status, it.message = Status.UNCHANGED, _("Escluso")
            continue
        if idx in errors:
            it.status, it.message = Status.INVALID, errors[idx]
            continue
        if mode == "timestamps" or not it.new_name:
            it.new_name = it.name
        relocate = bool(it.target_dir) and norm_dir(it.target_dir) != norm_dir(it.directory)
        needs_file_op = mode != "timestamps" and (it.new_name != it.name or relocate or mode == "copy")
        if not needs_file_op:
            if it.ts_new:
                it.status, it.message = Status.OK, _("Solo data/ora")
            else:
                it.status = Status.UNCHANGED
            continue
        err = validate_name(it.new_name, windows)
        if err:
            it.status, it.message = Status.INVALID, err
            continue
        if check_permissions:
            if mode != "copy" and not can_write(it.directory):
                it.status, it.message = Status.ERROR, _("Cartella non scrivibile")
                continue
            if it.dest_dir != it.directory and not can_write(it.dest_dir):
                it.status, it.message = Status.ERROR, _("Destinazione non scrivibile")
                continue
        it.status = Status.OK
        pending.append(it)

    if pending:
        _resolve_collisions(pending, cache, collision_mode, mode)

    for it in items:
        s = it.status
        if s == Status.OK:
            stats.to_rename += 1
            if it.ts_new:
                stats.timestamps += 1
        elif s == Status.UNCHANGED:
            stats.unchanged += 1
        elif s == Status.COLLISION:
            stats.collisions += 1
        elif s == Status.INVALID:
            stats.invalid += 1
        elif s == Status.ERROR:
            stats.errors += 1
    return stats


def _resolve_collisions(pending: list[FileItem], cache: dict[str, set[str]],
                        collision_mode: str, mode: str) -> None:
    """Occupazione finale per cartella = su disco − in uscita + destinazioni."""
    disk: dict[str, set[str]] = {}

    def disk_of(directory: str) -> set[str]:
        key = norm_dir(directory)
        names = disk.get(key)
        if names is None:
            raw = cache.get(directory)
            if raw is None:
                raw = cache[directory] = list_dir_entries(directory)
            names = disk[key] = raw
        return names

    moving = mode in ("rename", "move")
    leaving: dict[str, Counter] = defaultdict(Counter)
    if moving:
        for it in pending:
            leaving[norm_dir(it.directory)][norm_name(it.name)] += 1

    def target_key(it: FileItem) -> tuple[str, str]:
        return norm_dir(it.dest_dir), norm_name(it.new_name)

    for it in pending:
        disk_of(it.dest_dir)

    if collision_mode == "suffix":
        taken: dict[str, set[str]] = {}
        for it in pending:
            d, n = target_key(it)
            if d not in taken:
                taken[d] = {x for x in disk[d] if leaving[d][x] == 0}
            if n in taken[d]:
                it.new_name = _unique_variant(it.new_name, taken[d], it.is_dir)
                it.message = _("Nome già in uso: aggiunto suffisso")
            taken[d].add(norm_name(it.new_name))
        return

    # "Segnala e salta": punto fisso, perché un elemento escluso resta dov'è
    # e può a sua volta occupare il nome cercato da un altro.
    while pending:
        counts = Counter(target_key(it) for it in pending)
        still: list[FileItem] = []
        collided = False
        for it in pending:
            d, n = key = target_key(it)
            on_disk = n in disk[d] and leaving[d][n] == 0
            if on_disk:
                it.status, it.message = Status.COLLISION, _("Esiste già nella destinazione")
            elif counts[key] > 1:
                it.status, it.message = Status.COLLISION, _("Duplicato nella cartella")
            else:
                still.append(it)
                continue
            collided = True
            if moving:
                leaving[norm_dir(it.directory)][norm_name(it.name)] -= 1
        pending = still
        if not collided:
            break


def build_operations(items: Iterable[FileItem], mode: str = "rename") -> list[Operation]:
    ops = []
    for it in items:
        if it.status != Status.OK:
            continue
        relocate = it.dest_dir != it.directory
        if mode == "timestamps" or (it.new_name == it.name and not relocate and mode != "copy"):
            if it.ts_new:
                ops.append(Operation("timestamps", it.directory, it.name, it.directory, it.name,
                                     it.is_dir, it.ts_new))
            continue
        ops.append(Operation(mode, it.directory, it.name, it.dest_dir, it.new_name, it.is_dir,
                             it.ts_new))
    return ops


# --------------------------------------------------------------------------- #
#  Esecuzione                                                                  #
# --------------------------------------------------------------------------- #
class Journal:
    """Destinazione delle operazioni fisiche (vedi ``rollback.RollbackLog``)."""

    def record(self, entry: dict) -> None:  # pragma: no cover
        pass


ProgressCb = Callable[[int, int], None]


def _key(directory: str, name: str) -> tuple[str, str]:
    return norm_dir(directory), norm_name(name)


def plan(ops: list[Operation]) -> list[tuple[int, list[Operation], list[Operation]]]:
    """Livelli (profondità decrescente) con operazioni dirette e via nome temporaneo."""
    sources = {_key(op.src_dir, op.src_name) for op in ops}
    levels: dict[int, tuple[list, list]] = defaultdict(lambda: ([], []))
    for op in ops:
        dst = _key(op.dst_dir, op.dst_name)
        needs_temp = dst in sources       # include il cambio di sole maiuscole
        levels[path_depth(op.src_dir)][1 if needs_temp else 0].append(op)
    return [(depth, *levels[depth]) for depth in sorted(levels, reverse=True)]


def _temp_name(directory: str, token: str, i: int) -> str:
    name = f"~fs{token}{i:06d}.tmp"
    while fsutil.exists(os.path.join(directory, name)):
        name = f"~fs{uuid.uuid4().hex[:8]}{i:06d}.tmp"
    return name


def _err(exc: OSError) -> str:
    if isinstance(exc, PermissionError):
        return _("Permesso negato (file in uso o di sola lettura?)")
    if isinstance(exc, FileNotFoundError):
        return _("File non trovato (spostato o eliminato?)")
    if isinstance(exc, FileExistsError):
        return str(exc)
    return exc.strerror or str(exc)


class _Executor:
    def __init__(self, journal, progress, cancel, progress_every):
        self.journal = journal
        self.progress = progress
        self.cancel = cancel
        self.every = progress_every
        self.result = ExecutionResult()

    def cancelled(self) -> bool:
        if self.cancel is not None and self.cancel():
            self.result.cancelled = True
        return self.result.cancelled

    def tick(self, force: bool = False) -> None:
        r = self.result
        if self.progress is not None and (force or r.done % self.every == 0):
            self.progress(r.done, r.total)

    def record(self, **entry) -> None:
        if self.journal is not None:
            self.journal.record(entry)

    def ensure_dir(self, directory: str) -> None:
        for created in fsutil.makedirs(directory):
            self.record(t="mkdir", path=created)

    def move(self, src: str, dst: str, is_dir: bool) -> None:
        self.ensure_dir(os.path.dirname(dst))
        fsutil.rename(src, dst)
        self.record(t="mv", src=src, dst=dst, dir=is_dir)

    def set_times(self, path: str, times: Timestamps | None) -> None:
        if not times:
            return
        try:
            old = fsutil.get_times(path)
            warning = fsutil.set_times(path, *times)
            self.record(t="ts", path=path, old=list(old), new=list(times))
            if warning and warning not in self.result.warnings:
                self.result.warnings.append(warning)
        except OSError as exc:
            self.result.errors.append((path, _("Data/ora: {error}").format(error=_err(exc))))

    def complete(self, op: Operation) -> None:
        r = self.result
        r.completed.append(op)
        if op.moves:
            r.moved[op.src] = op.dst
        r.done += 1
        self.tick()

    # ------------------------------------------------------------------ fasi
    def run_copies(self, ops: list[Operation]) -> None:
        for op in ops:
            if self.cancelled():
                return
            try:
                self.ensure_dir(op.dst_dir)
                fsutil.copy(op.src, op.dst)
                self.record(t="cp", src=op.src, dst=op.dst, dir=op.is_dir)
            except OSError as exc:
                self.result.errors.append((op.src, _err(exc)))
                continue
            self.set_times(op.dst, op.times)
            self.complete(op)

    def run_moves(self, ops: list[Operation]) -> None:
        token = uuid.uuid4().hex[:6]
        for _depth, direct, via_temp in plan(ops):
            for op in direct:
                if self.cancelled():
                    return
                try:
                    self.move(op.src, op.dst, op.is_dir)
                except OSError as exc:
                    self.result.errors.append((op.src, _err(exc)))
                    continue
                self.set_times(op.dst, op.times)
                self.complete(op)
            if not via_temp:
                continue
            # fase temporanea: libera i nomi coinvolti in catene/scambi
            moved: list[tuple[Operation, str]] = []
            for i, op in enumerate(via_temp):
                if self.cancelled():
                    break
                tmp = os.path.join(op.src_dir, _temp_name(op.src_dir, token, i))
                try:
                    self.move(op.src, tmp, op.is_dir)
                    moved.append((op, tmp))
                except OSError as exc:
                    self.result.errors.append((op.src, _err(exc)))
            if self.result.cancelled:
                for op, tmp in reversed(moved):     # riporta indietro
                    try:
                        self.move(tmp, op.src, op.is_dir)
                    except OSError as exc:
                        self.result.errors.append(
                            (tmp, _("Annullamento: {error} (lasciato come {name})").format(
                                error=_err(exc), name=os.path.basename(tmp))))
                return
            # fase finale: sempre completata per non lasciare nomi temporanei
            for op, tmp in moved:
                try:
                    self.move(tmp, op.dst, op.is_dir)
                except OSError as exc:
                    msg = _err(exc)
                    try:
                        self.move(tmp, op.src, op.is_dir)
                        msg += _(" (ripristinato il nome originale)")
                    except OSError:
                        msg += _(" (lasciato come {name})").format(name=os.path.basename(tmp))
                    self.result.errors.append((op.src, msg))
                    continue
                self.set_times(op.dst, op.times)
                self.complete(op)

    def run_timestamps(self, ops: list[Operation]) -> None:
        for op in ops:
            if self.cancelled():
                return
            before = len(self.result.errors)
            self.set_times(op.src, op.times)
            if len(self.result.errors) == before:
                self.complete(op)


def execute(
    ops: list[Operation],
    journal: Journal | None = None,
    progress: ProgressCb | None = None,
    cancel: Callable[[], bool] | None = None,
    progress_every: int = 100,
) -> ExecutionResult:
    """Esegue le operazioni. Non sovrascrive mai file esistenti."""
    ex = _Executor(journal, progress, cancel, progress_every)
    ex.result.total = len(ops)
    copies = [op for op in ops if op.mode == "copy"]
    moves = [op for op in ops if op.mode in ("rename", "move")]
    stamps = [op for op in ops if op.mode == "timestamps"]
    # le copie leggono le sorgenti prima che qualcosa venga spostato
    ex.run_copies(copies)
    if not ex.result.cancelled:
        ex.run_moves(moves)
    if not ex.result.cancelled:
        ex.run_timestamps(stamps)
    ex.tick(True)
    return ex.result


# --------------------------------------------------------------------------- #
#  Aggiornamento della lista dopo l'esecuzione                                 #
# --------------------------------------------------------------------------- #
_DONE_MESSAGES = {"rename": N_("Rinominato"), "move": N_("Spostato"), "copy": N_("Copiato"),
                  "timestamps": N_("Data/ora aggiornata")}


def apply_results(items: list[FileItem], result: ExecutionResult,
                  dir_entries: dict[str, set[str]] | None = None,
                  messages: dict[str, str] | None = None) -> None:
    """Aggiorna nomi, cartelle (anche dei figli di cartelle rinominate) e stati."""
    msgs = {**_DONE_MESSAGES, **(messages or {})}
    index: dict[str, FileItem] = {norm_dir(it.path): it for it in items}
    touched_dirs: set[str] = set()
    for op in result.completed:
        it = index.pop(norm_dir(op.src), None)
        touched_dirs.update((op.src_dir, op.dst_dir))
        if op.moves:
            if op.is_dir:                         # aggiorna i contenuti della cartella
                old_prefix = op.src + os.sep
                old_n, prefix_n = norm_dir(op.src), norm_dir(old_prefix)
                for child in items:
                    nd = norm_dir(child.directory)
                    if nd == old_n or nd.startswith(prefix_n):
                        k = norm_dir(child.path)
                        index.pop(k, None)
                        child.directory = op.dst + child.directory[len(op.src):]
                        index[norm_dir(child.path)] = child
                if dir_entries is not None:
                    for d in [d for d in dir_entries if norm_dir(d) == old_n
                              or norm_dir(d).startswith(prefix_n)]:
                        del dir_entries[d]
            if it is not None:
                it.directory, it.name = op.dst_dir, op.dst_name
                index[norm_dir(it.path)] = it
        if it is not None:
            if op.moves or op.mode == "timestamps":
                index[norm_dir(it.path)] = it
            it.new_name = it.name
            it.target_dir = ""
            it.ts_new = None
            it.status = Status.DONE
            it.message = _(msgs.get(op.mode, N_("Completato")))
            if op.mode == "copy":
                it.message += f" → {op.dst}"
            if op.times or op.mode == "timestamps":
                refresh_item(it)
    failed = dict(result.errors)
    for it in items:
        msg = failed.get(it.path)
        if msg is not None and it.status != Status.DONE:
            it.status, it.message = Status.FAILED, msg
    if dir_entries is not None:
        for d in touched_dirs:
            if os.path.isdir(d):
                dir_entries[d] = list_dir_entries(d)
