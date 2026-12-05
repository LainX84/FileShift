"""Modello Qt virtuale per l'anteprima (Nome originale → Nuovo nome).

``QTableView`` chiede i dati solo per le righe visibili, quindi il costo di
disegno non dipende dal numero di file. Filtro e ordinamento sono implementati
direttamente su una lista di indici (niente ``QSortFilterProxyModel`` e niente
``lessThan`` Python chiamato milioni di volte): con 50.000 righe restano
nell'ordine di poche decine di millisecondi.
"""
from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QApplication, QStyle

from .core.i18n import N_, _
from .core.models import PROBLEM_STATUSES, FileItem, Status
from .core.scanner import natural_key
from .core.tags import Template, render_for_item
from .theme import STATUS_COLORS

COLUMNS = (N_("Nome"), N_("Nuovo nome"), N_("Stato"), N_("Info"), N_("Nuova data"),
           N_("Percorso"), N_("Destinazione"), N_("Dimensione"), N_("Modificato"))
(COL_NAME, COL_NEW, COL_STATUS, COL_INFO, COL_TS, COL_PATH, COL_DEST, COL_SIZE,
 COL_DATE) = range(len(COLUMNS))

FILTERS = {
    "all": N_("Tutti"),
    "changed": N_("Da rinominare"),
    "problems": N_("Collisioni ed errori"),
    "unchanged": N_("Invariati"),
    "done": N_("Rinominati"),
}
_PROBLEMS = PROBLEM_STATUSES


def _fmt_ts(ts: float | None) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else ""


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


class PreviewModel(QAbstractTableModel):
    enabledToggled = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: list[FileItem] = []
        self._rows: list[int] = []
        self._filter_text = ""
        self._filter_status = "all"
        self._sort: tuple[int, Qt.SortOrder] | None = None
        self._dark = False
        self._brush_cache: dict[str, QBrush] = {}
        self._bold = QFont()
        self._bold.setBold(True)
        self._file_icon = QApplication.style().standardIcon(QStyle.SP_FileIcon)
        self._dir_icon = QApplication.style().standardIcon(QStyle.SP_DirIcon)
        self._info_tpl: Template | None = None
        self._info_cache: dict[int, str] = {}

    # ------------------------------------------------------------------ API
    def set_items(self, items: list[FileItem]) -> None:
        self.beginResetModel()
        self._items = items
        self._rows = self._compute_rows()
        self.endResetModel()

    def items(self) -> list[FileItem]:
        return self._items

    def item_at(self, row: int) -> FileItem | None:
        if 0 <= row < len(self._rows):
            return self._items[self._rows[row]]
        return None

    def visible_items(self) -> list[FileItem]:
        return [self._items[i] for i in self._rows]

    def set_info_template(self, text: str) -> None:
        """Colonna "Info": modello con tag reso solo per le righe visibili (lazy)."""
        text = text.strip()
        self._info_tpl = Template(text) if text else None
        self._info_cache.clear()
        if self._rows:
            self.dataChanged.emit(self.index(0, COL_INFO),
                                  self.index(len(self._rows) - 1, COL_INFO))

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        self._brush_cache.clear()
        self.refresh()

    def set_filter(self, text: str | None = None, status: str | None = None) -> None:
        if text is not None:
            self._filter_text = text.strip().casefold()
        if status is not None:
            self._filter_status = status
        self.beginResetModel()
        self._rows = self._compute_rows()
        self.endResetModel()

    def refresh(self) -> None:
        """Ridisegna (i dati sono cambiati, le righe no)."""
        self._info_cache.clear()
        if self._rows:
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(len(self._rows) - 1, len(COLUMNS) - 1))

    def refilter(self) -> None:
        """Ricalcola righe visibili (dopo che stati/nomi sono cambiati)."""
        if self._filter_text or self._filter_status != "all":
            self.set_filter()
        else:
            self.refresh()

    def remove_items(self, rows: list[int]) -> None:
        drop = {self._rows[r] for r in rows if 0 <= r < len(self._rows)}
        if not drop:
            return
        self.beginResetModel()
        self._items[:] = [it for i, it in enumerate(self._items) if i not in drop]
        self._rows = self._compute_rows()
        self.endResetModel()

    def set_enabled(self, rows: list[int], enabled: bool) -> None:
        for r in rows:
            item = self.item_at(r)
            if item is not None:
                item.enabled = enabled
        self.refresh()
        self.enabledToggled.emit()

    # ------------------------------------------------------- filtro/ordinamento
    def _match(self, it: FileItem) -> bool:
        f = self._filter_status
        if f == "changed" and it.status != Status.OK:
            return False
        if f == "problems" and it.status not in _PROBLEMS:
            return False
        if f == "unchanged" and it.status != Status.UNCHANGED:
            return False
        if f == "done" and it.status != Status.DONE:
            return False
        t = self._filter_text
        if t and t not in it.name.casefold() and t not in it.new_name.casefold() \
                and t not in it.directory.casefold():
            return False
        return True

    def _compute_rows(self) -> list[int]:
        if not self._filter_text and self._filter_status == "all":
            rows = list(range(len(self._items)))
        else:
            rows = [i for i, it in enumerate(self._items) if self._match(it)]
        if self._sort is not None:
            col, order = self._sort
            key = self._sort_key(col)
            rows.sort(key=lambda i: key(self._items[i]),
                      reverse=order == Qt.DescendingOrder)
        return rows

    @staticmethod
    def _sort_key(col: int):
        if col == COL_NAME:
            return lambda it: natural_key(it.name)
        if col == COL_NEW:
            return lambda it: natural_key(it.new_name or it.name)
        if col == COL_PATH:
            return lambda it: (natural_key(it.directory), natural_key(it.name))
        if col == COL_DEST:
            return lambda it: natural_key(it.new_path)
        if col == COL_STATUS:
            return lambda it: (-int(it.status in _PROBLEMS), int(it.status))
        if col == COL_SIZE:
            return lambda it: it.size
        if col == COL_TS:
            return lambda it: (it.ts_new or (0,))[0] or 0
        if col == COL_INFO:
            return lambda it: natural_key(it.name)
        return lambda it: it.mtime

    def sort(self, column: int, order: Qt.SortOrder = Qt.AscendingOrder) -> None:
        self.layoutAboutToBeChanged.emit()
        self._sort = (column, order)
        self._rows = self._compute_rows()
        self.layoutChanged.emit()

    # ------------------------------------------------------------ Qt model API
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return _(COLUMNS[section])
        return None

    def flags(self, index):
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() == COL_NAME:
            base |= Qt.ItemIsUserCheckable
        return base

    def _brush(self, color: str) -> QBrush:
        b = self._brush_cache.get(color)
        if b is None:
            b = self._brush_cache[color] = QBrush(QColor(color))
        return b

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        it = self._items[self._rows[index.row()]]
        col = index.column()
        if role == Qt.DisplayRole:
            if col == COL_NAME:
                return it.name
            if col == COL_NEW:
                return it.new_name or it.name
            if col == COL_PATH:
                return it.directory
            if col == COL_DEST:
                return it.dest_dir if it.status != Status.UNCHANGED else ""
            if col == COL_TS:
                if it.ts_new:
                    return _fmt_ts(next((t for t in it.ts_new if t is not None), None))
                return ""
            if col == COL_INFO:
                if self._info_tpl is None:
                    return ""
                key = id(it)
                value = self._info_cache.get(key)
                if value is None:
                    value = self._info_cache[key] = render_for_item(self._info_tpl, it)
                return value
            if col == COL_STATUS:
                return it.message if it.status in _PROBLEMS and it.message else it.status.label
            if col == COL_SIZE:
                return "" if it.is_dir else human_size(it.size)
            if col == COL_DATE:
                return datetime.fromtimestamp(it.mtime).strftime("%Y-%m-%d %H:%M")
            return None
        if role == Qt.CheckStateRole and col == COL_NAME:
            return Qt.Checked if it.enabled else Qt.Unchecked
        if role == Qt.DecorationRole and col == COL_NAME:
            return self._dir_icon if it.is_dir else self._file_icon
        colors = STATUS_COLORS[self._dark].get(it.status)
        if role == Qt.ForegroundRole and colors:
            if col == COL_STATUS or (col in (COL_NEW, COL_TS) and it.status != Status.UNCHANGED):
                return self._brush(colors[0])
            if not it.enabled:
                return self._brush("#8b929b")
        if role == Qt.BackgroundRole and colors and colors[1] and col in (COL_NEW, COL_STATUS):
            return self._brush(colors[1])
        if role == Qt.FontRole and col == COL_NEW and it.status == Status.OK:
            return self._bold
        if role == Qt.ToolTipRole:
            if col == COL_PATH:
                return os.path.join(it.directory, it.name)
            if it.message:
                return it.message
            if col == COL_NEW:
                return it.new_path if it.dest_dir != it.directory else it.new_name
            if col == COL_TS and it.ts_new:
                labels = (_("modifica"), _("accesso"), _("creazione"))
                return "\n".join(f"{lab}: {_fmt_ts(t)}" for lab, t in zip(labels, it.ts_new, strict=False)
                                 if t is not None)
        if role == Qt.TextAlignmentRole and col == COL_SIZE:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if role == Qt.CheckStateRole and index.column() == COL_NAME:
            it = self._items[self._rows[index.row()]]
            it.enabled = Qt.CheckState(value) == Qt.Checked
            self.dataChanged.emit(index, self.index(index.row(), len(COLUMNS) - 1))
            self.enabledToggled.emit()
            return True
        return False
