"""Cronologia dei batch: journal anti-crash, log JSON e Undo/Rollback.

Ogni operazione **fisica** (``mv``, ``cp``, ``mkdir``, ``ts``) viene aggiunta
subito a un journal ``.jsonl`` UTF-8. Al termine il journal diventa un log
``.json`` leggibile. L'Undo ripercorre le operazioni fisiche **al contrario**:
essendo la sequenza originale valida (scambi, catene, cartelle annidate,
spostamenti tra dischi), lo è anche quella inversa. Le voci già
ripristinate a mano vengono saltate; un log già annullato non viene rieseguito.
"""
from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import __app_name__, __version__
from . import fsutil
from .i18n import _
from .models import ExecutionResult, Operation
from .paths import PORTABLE_MARKERS, app_base_dir, data_dir, is_portable  # noqa: F401
from .renamer import Journal

LOG_FORMAT = "fileshift-log"
LOG_VERSION = 1


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


# --------------------------------------------------------------------------- #
#  Journal + log                                                               #
# --------------------------------------------------------------------------- #
class RollbackLog(Journal):
    """Scrive il journal durante l'esecuzione e il log JSON finale."""

    def __init__(self, kind: str = "rename", directory: Path | None = None,
                 note: str = "", mode: str = "rename") -> None:
        self.kind = kind            # rename (= qualsiasi batch) | undo
        self.mode = mode            # rename | copy | move | timestamps
        self.note = note
        self.created = datetime.now()
        self.id = f"{self.created:%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:4]}"
        self.dir = directory or logs_dir()
        self.journal_path = self.dir / f"{self.kind}_{self.id}.jsonl"
        self.log_path = self.dir / f"{self.kind}_{self.id}.json"
        self.entries: list[dict] = []
        self._fh = open(self.journal_path, "w", encoding="utf-8", buffering=1, newline="\n")
        self._fh.write(json.dumps({"id": self.id, "kind": kind, "mode": mode,
                                   "created": self.created.isoformat()}, ensure_ascii=False) + "\n")

    def record(self, entry: dict) -> None:
        self.entries.append(entry)
        self._fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def finish(self, result: ExecutionResult, undo_of: str | None = None) -> str | None:
        """Chiude il journal e scrive il log JSON. Restituisce il percorso del log."""
        self.close()
        if not self.entries:
            self.journal_path.unlink(missing_ok=True)
            return None
        status = "cancelled" if result.cancelled else ("partial" if result.errors else "completed")
        data = build_log_dict(self.id, self.kind, self.mode, self.created, self.entries, status,
                              result.done, result.errors, undo_of=undo_of, note=self.note,
                              warnings=result.warnings)
        _atomic_write_json(self.log_path, data)
        self.journal_path.unlink(missing_ok=True)
        result.log_path = str(self.log_path)
        return str(self.log_path)


def build_log_dict(log_id: str, kind: str, mode: str, created: datetime, entries: list[dict],
                   status: str, count: int, errors=None, undo_of=None, note: str = "",
                   warnings=None) -> dict:
    return {
        "format": LOG_FORMAT,
        "version": LOG_VERSION,
        "app": f"{__app_name__} {__version__}",
        "id": log_id,
        "kind": kind,
        "mode": mode,
        "created": created.isoformat(timespec="microseconds"),
        "finished": datetime.now().isoformat(timespec="seconds"),
        "status": status,
        "undone": False,
        "undo_of": undo_of,
        "note": note,
        "count": count,
        "ops": entries,
        "errors": [{"path": p, "error": e} for p, e in (errors or [])],
        "warnings": list(warnings or []),
    }


def _atomic_write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


@dataclass(slots=True)
class LogInfo:
    path: str
    id: str
    kind: str
    mode: str
    created: str
    status: str
    count: int
    undone: bool
    note: str = ""
    data: dict = field(default_factory=dict, repr=False)

    @property
    def entries(self) -> list[dict]:
        return self.data.get("ops", [])

    @property
    def copies(self) -> int:
        return sum(1 for e in self.entries if e.get("t") == "cp")


def load_log(path: str | Path) -> LogInfo:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("format") != LOG_FORMAT:
        raise ValueError(_("Il file non è un log di FileShift"))
    return LogInfo(str(path), data.get("id", ""), data.get("kind", "rename"),
                   data.get("mode", "rename"), data.get("created", ""), data.get("status", ""),
                   int(data.get("count", 0)), bool(data.get("undone")), data.get("note", ""), data)


def list_logs(directory: Path | None = None) -> list[LogInfo]:
    """Log presenti, dal più recente."""
    out = []
    for p in (directory or logs_dir()).glob("*.json"):
        try:
            out.append(load_log(p))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    out.sort(key=lambda log: (log.created, log.id), reverse=True)
    return out


def last_undoable(directory: Path | None = None) -> LogInfo | None:
    for log in list_logs(directory):
        if log.kind != "undo" and not log.undone:
            return log
    return None


def find_log(ref: str, directory: Path | None = None) -> LogInfo | None:
    """Log per percorso o per id (anche parziale)."""
    if os.path.isfile(ref):
        return load_log(ref)
    for log in list_logs(directory):
        if log.id == ref or log.id.startswith(ref):
            return log
    return None


def mark_undone(log: LogInfo, undo_log_path: str | None) -> None:
    log.data["undone"] = True
    log.data["undone_by"] = undo_log_path
    log.undone = True
    _atomic_write_json(Path(log.path), log.data)


def undo(
    log: LogInfo,
    progress: Callable[[int, int], None] | None = None,
    cancel: Callable[[], bool] | None = None,
    directory: Path | None = None,
) -> ExecutionResult:
    """Ripristina lo stato precedente a un batch (rinomine, spostamenti, copie, date)."""
    if log.undone:
        return ExecutionResult(errors=[(log.path, _("Questo batch è già stato annullato"))])
    journal = RollbackLog("undo", directory or Path(log.path).parent,
                          note=_("Annullamento di {id}").format(id=log.id), mode=log.mode)
    result = _undo_entries(log.entries, journal, progress, cancel)
    undo_path = journal.finish(result, undo_of=log.id)
    if not result.cancelled and not result.errors:
        mark_undone(log, undo_path)
    return result


def _is_temp(path: str) -> bool:
    name = os.path.basename(path)
    return name.startswith("~fs") and name.endswith(".tmp")


def _counts(entry: dict) -> bool:
    """Le tappe intermedie sui nomi temporanei non contano come file distinti."""
    kind = entry.get("t")
    return kind in ("cp", "ts") or (kind == "mv" and not _is_temp(entry["dst"]))


def _undo_entries(entries: list[dict], journal: RollbackLog, progress, cancel) -> ExecutionResult:
    result = ExecutionResult(total=sum(1 for e in entries if _counts(e)))
    for n, entry in enumerate(reversed(entries)):
        if cancel is not None and cancel():
            result.cancelled = True
            break
        kind = entry.get("t")
        try:
            if kind == "mv":
                src, dst = entry["src"], entry["dst"]
                if fsutil.exists(src) and not fsutil.exists(dst):
                    pass                                   # già ripristinato
                elif not fsutil.exists(dst):
                    raise FileNotFoundError(_("non trovato: {path}").format(path=dst))
                else:
                    fsutil.makedirs(os.path.dirname(src))
                    fsutil.rename(dst, src)
                    journal.record({"t": "mv", "src": dst, "dst": src, "dir": entry.get("dir")})
                    op = Operation("move", os.path.dirname(dst), os.path.basename(dst),
                                   os.path.dirname(src), os.path.basename(src),
                                   bool(entry.get("dir")))
                    result.completed.append(op)
                    result.moved[dst] = src
                result.done += _counts(entry)
            elif kind == "cp":
                if fsutil.exists(entry["dst"]):
                    fsutil.remove(entry["dst"])
                result.done += 1
            elif kind == "mkdir":
                try:
                    os.rmdir(fsutil.long_path(entry["path"]))       # solo se vuota
                except OSError:
                    pass
            elif kind == "ts":
                old = entry["old"]
                new = entry["new"]
                if fsutil.exists(entry["path"]):
                    # ripristina solo le date che erano state cambiate
                    fsutil.set_times(entry["path"],
                                     old[0] if new[0] is not None else None,
                                     old[1] if new[1] is not None else None,
                                     old[2] if new[2] is not None else None)
                    journal.record({"t": "ts", "path": entry["path"], "old": new, "new": old})
                    result.completed.append(Operation("timestamps", os.path.dirname(entry["path"]),
                                                      os.path.basename(entry["path"]),
                                                      os.path.dirname(entry["path"]),
                                                      os.path.basename(entry["path"])))
                result.done += 1
        except OSError as exc:
            result.errors.append((entry.get("dst") or entry.get("path", "?"), exc.strerror or str(exc)))
        if progress is not None and n % 100 == 0:
            progress(result.done, result.total)
    if progress is not None:
        progress(result.done, result.total)
    return result


# --------------------------------------------------------------------------- #
#  Recupero dopo crash                                                         #
# --------------------------------------------------------------------------- #
def incomplete_journals(directory: Path | None = None) -> list[Path]:
    return sorted((directory or logs_dir()).glob("*.jsonl"))


def read_journal(path: str | Path) -> tuple[dict, list[dict]]:
    header: dict = {}
    entries: list[dict] = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                break                     # riga troncata dal crash
            if n == 0 and "t" not in rec:
                header = rec
            else:
                entries.append(rec)
    return header, entries


def recover_journal(path: str | Path, revert: bool = True) -> tuple[int, list[tuple[str, str]]]:
    """Gestisce un journal rimasto da un batch interrotto.

    ``revert=True``: annulla le operazioni già eseguite (ordine inverso).
    ``revert=False``: mantiene lo stato attuale e salva un log JSON per l'Undo.
    """
    path = Path(path)
    header, entries = read_journal(path)
    if revert:
        note = _("Ripristino batch interrotto {name}").format(name=path.stem)
        journal = RollbackLog("undo", path.parent, note=note)
        result = _undo_entries(entries, journal, None, None)
        journal.finish(result)
        if not result.errors:
            path.unlink(missing_ok=True)
        return len(result.completed), result.errors
    created = datetime.fromisoformat(header["created"]) if "created" in header else datetime.now()
    count = sum(1 for e in entries if _counts(e))
    data = build_log_dict(header.get("id", path.stem), header.get("kind", "rename"),
                          header.get("mode", "rename"), created, entries, "interrupted", count,
                          note=_("Recuperato da batch interrotto"))
    _atomic_write_json(path.with_suffix(".json"), data)
    path.unlink(missing_ok=True)
    return count, []


