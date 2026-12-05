"""Widget riutilizzabili: lista regole, editor automatico, pannello tag, cronologia."""
from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .core.i18n import _
from .core.rules import METHODS, FieldSpec
from .core.rules import RenameMethod as Rule
from .core.tags import TAGS_HELP


def methods_in_order():
    return sorted(METHODS.values(), key=lambda c: c.NUMBER)


def panel_header(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("PanelHeader")
    return label


# --------------------------------------------------------------------------- #
#  Lista dei metodi                                                            #
# --------------------------------------------------------------------------- #
class RuleListWidget(QListWidget):
    """Lista ordinabile (drag&drop) delle regole con checkbox di abilitazione."""

    rulesReordered = Signal()
    ruleToggled = Signal(int, bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setUniformItemSizes(True)
        self._rules: list[Rule] = []
        self._updating = False
        self.itemChanged.connect(self._on_item_changed)
        self.model().rowsMoved.connect(self._on_rows_moved)

    def set_rules(self, rules: list[Rule], select: int | None = None) -> None:
        self._updating = True
        self._rules = rules
        self.clear()
        for i, rule in enumerate(rules):
            item = QListWidgetItem(self._text(i, rule))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
            item.setCheckState(Qt.Checked if rule.enabled else Qt.Unchecked)
            item.setData(Qt.UserRole, id(rule))
            item.setToolTip(rule.DESCRIPTION)
            self.addItem(item)
        self._updating = False
        if rules:
            self.setCurrentRow(min(select if select is not None else 0, len(rules) - 1))

    @staticmethod
    def _text(i: int, rule: Rule) -> str:
        return f"{i + 1}: {rule.describe()}"

    def refresh_texts(self) -> None:
        self._updating = True
        for i, rule in enumerate(self._rules):
            item = self.item(i)
            if item is not None:
                item.setText(self._text(i, rule))
        self._updating = False

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._updating:
            return
        row = self.row(item)
        if 0 <= row < len(self._rules):
            enabled = item.checkState() == Qt.Checked
            if self._rules[row].enabled != enabled:
                self._rules[row].enabled = enabled
                self.ruleToggled.emit(row, enabled)

    def _on_rows_moved(self, *_args) -> None:
        by_id = {id(r): r for r in self._rules}
        new_order = [by_id[self.item(i).data(Qt.UserRole)] for i in range(self.count())]
        self._rules[:] = new_order
        self.refresh_texts()
        self.rulesReordered.emit()


# --------------------------------------------------------------------------- #
#  Editor automatico dei campi di una regola                                   #
# --------------------------------------------------------------------------- #
class RuleEditor(QWidget):
    """Costruisce il form di un metodo leggendo ``FIELDS`` (con visibilità condizionale)."""

    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rule: Rule | None = None
        self._template_edits: list[QLineEdit] = []
        self._last_template: QLineEdit | None = None
        self._rows: list[tuple[FieldSpec, QWidget, QLabel | None]] = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._title = QLabel()
        self._title.setStyleSheet("font-weight:600; font-size:13px;")
        self._desc = QLabel()
        self._desc.setWordWrap(True)
        self._desc.setStyleSheet("color: palette(placeholder-text);")
        self._form_host = QWidget()
        self._form = QFormLayout(self._form_host)
        self._form.setContentsMargins(0, 6, 0, 0)
        self._form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self._form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self._layout.addWidget(self._title)
        self._layout.addWidget(self._desc)
        self._layout.addWidget(self._form_host)
        self._layout.addStretch(1)
        self.set_rule(None)

    @property
    def has_template(self) -> bool:
        return bool(self._template_edits)

    def set_rule(self, rule: Rule | None) -> None:
        self._rule = rule
        self._template_edits.clear()
        self._last_template = None
        self._rows.clear()
        while self._form.rowCount():
            self._form.removeRow(0)
        if rule is None:
            self._title.setText(_("Nessun metodo selezionato"))
            self._desc.setText(_("Aggiungi un metodo con i pulsanti in basso o con “+”."))
            return
        self._title.setText(f"{rule.NUMBER}. {_(rule.LABEL)}")
        self._desc.setText(_(rule.DESCRIPTION))
        for spec in rule.FIELDS:
            widget = self._make_field(spec, getattr(rule, spec.key))
            if spec.tooltip:
                widget.setToolTip(_(spec.tooltip))
            if spec.kind == "bool":
                self._form.addRow("", widget)
                label = self._form.labelForField(widget)
            elif spec.kind in ("text", "code"):
                label = QLabel(_(spec.label) + ":")
                self._form.addRow(label)
                self._form.addRow(widget)
            else:
                self._form.addRow(_(spec.label) + ":", widget)
                label = self._form.labelForField(widget)
            self._rows.append((spec, widget, label))
        self._update_visibility()

    def _update_visibility(self) -> None:
        if self._rule is None:
            return
        values = self._rule.values()
        for spec, widget, label in self._rows:
            visible = spec.visible(values)
            widget.setVisible(visible)
            if label is not None:
                label.setVisible(visible)

    def _make_field(self, spec: FieldSpec, value: Any) -> QWidget:
        if spec.kind == "bool":
            w = QCheckBox(_(spec.label))
            w.setChecked(bool(value))
            w.toggled.connect(lambda v, k=spec.key: self._set(k, bool(v)))
            return w
        if spec.kind == "int":
            w = QSpinBox()
            w.setRange(spec.minimum, spec.maximum)
            w.setValue(int(value))
            w.valueChanged.connect(lambda v, k=spec.key: self._set(k, int(v)))
            return w
        if spec.kind == "choice":
            w = QComboBox()
            for val, label in spec.choices:
                w.addItem(_(label), val)
            w.setCurrentIndex(max(0, w.findData(value)))
            w.currentIndexChanged.connect(
                lambda _i, k=spec.key, cb=w: self._set(k, cb.currentData()))
            return w
        if spec.kind in ("text", "code"):
            return self._make_text(spec, str(value))
        edit = QLineEdit(str(value))
        edit.setClearButtonEnabled(True)
        edit.textChanged.connect(lambda v, k=spec.key: self._set(k, v))
        if spec.kind == "datetime":
            edit.setPlaceholderText(_("AAAA-MM-GG HH:MM:SS"))
            return edit
        if spec.kind == "file":
            return self._with_button(edit, "…", _("Scegli file"),
                                     lambda e=edit: self._browse_file(e))
        if spec.kind != "template":
            return edit
        self._template_edits.append(edit)
        if self._last_template is None:
            self._last_template = edit
        edit.installEventFilter(self)
        btn = QToolButton()
        btn.setText("</>")
        btn.setToolTip(_("Inserisci un tag"))
        btn.setPopupMode(QToolButton.InstantPopup)
        btn.setMenu(self._tags_menu(edit))
        return self._with_widget(edit, btn)

    def _make_text(self, spec: FieldSpec, value: str) -> QWidget:
        edit = QPlainTextEdit(value)
        edit.setTabChangesFocus(spec.kind == "text")
        edit.setMinimumHeight(150 if spec.kind == "code" else 90)
        if spec.kind == "code":
            mono = QFont("Consolas" if os.name == "nt" else "Menlo")
            mono.setStyleHint(QFont.Monospace)
            mono.setPointSize(max(9, self.font().pointSize()))
            edit.setFont(mono)
            edit.setLineWrapMode(QPlainTextEdit.NoWrap)
            edit.setTabStopDistance(4 * edit.fontMetrics().horizontalAdvance(" "))
        edit.textChanged.connect(lambda k=spec.key, e=edit: self._set(k, e.toPlainText()))
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(edit)
        load = QPushButton(_("Carica da file…"))
        load.setFlat(True)
        load.clicked.connect(lambda _c=False, e=edit: self._load_text(e))
        lay.addWidget(load, 0, Qt.AlignRight)
        return host

    @staticmethod
    def _with_widget(edit: QWidget, extra: QWidget) -> QWidget:
        host = QWidget()
        lay = QHBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(edit, 1)
        lay.addWidget(extra)
        return host

    def _with_button(self, edit: QLineEdit, text: str, tip: str, slot) -> QWidget:
        btn = QToolButton()
        btn.setText(text)
        btn.setToolTip(tip)
        btn.clicked.connect(slot)
        return self._with_widget(edit, btn)

    def _browse_file(self, edit: QLineEdit) -> None:
        path, _flt = QFileDialog.getOpenFileName(self, _("Scegli file"), edit.text() or "",
                                              _("Testo (*.txt *.csv *.lst);;Tutti i file (*)"))
        if path:
            edit.setText(path)

    def _load_text(self, edit: QPlainTextEdit) -> None:
        path, _flt = QFileDialog.getOpenFileName(self, _("Carica testo"), "",
                                              _("Testo/script (*.txt *.csv *.py *.js);;Tutti i file (*)"))
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig") as fh:
                edit.setPlainText(fh.read())
        except (OSError, UnicodeDecodeError) as exc:
            edit.setPlainText("# " + _("Impossibile leggere {path}: {error}").format(path=path, error=exc))

    def _tags_menu(self, edit: QLineEdit) -> QMenu:
        menu = QMenu(self)
        sub: dict[str, QMenu] = {}
        for cat, tag, desc in TAGS_HELP:
            if cat not in sub:
                sub[cat] = menu.addMenu(_(cat))
            act = QAction(f"{tag}   —   {_(desc)}", menu)
            act.triggered.connect(lambda _c=False, t=tag, e=edit: self._insert(e, t))
            sub[cat].addAction(act)
        return menu

    def eventFilter(self, obj, event):  # ricorda l'ultimo campo con tag usato
        if event.type() == event.Type.FocusIn and obj in self._template_edits:
            self._last_template = obj
        return super().eventFilter(obj, event)

    @staticmethod
    def _insert(edit: QLineEdit, tag: str) -> None:
        edit.insert(tag)
        edit.setFocus()

    def insert_tag(self, tag: str) -> bool:
        if self._last_template is None:
            return False
        self._insert(self._last_template, tag)
        return True

    def _set(self, key: str, value: Any) -> None:
        if self._rule is not None:
            self._rule.set(key, value)
            self._update_visibility()
            self.changed.emit()


# --------------------------------------------------------------------------- #
#  Elenco tag (doppio clic = inserisci)                                        #
# --------------------------------------------------------------------------- #
class TagTree(QTreeWidget):
    tagActivated = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setHeaderLabels([_("Tag"), _("Descrizione")])
        self.setRootIsDecorated(True)
        self.setIndentation(12)
        self.setUniformRowHeights(True)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        cats: dict[str, QTreeWidgetItem] = {}
        for cat, tag, desc in TAGS_HELP:
            parent_item = cats.get(cat)
            if parent_item is None:
                parent_item = cats[cat] = QTreeWidgetItem(self, [_(cat)])
                parent_item.setFirstColumnSpanned(True)
                parent_item.setExpanded(cat in ("Base", "Cartelle", "Contatori"))
            child = QTreeWidgetItem(parent_item, [tag, _(desc)])
            child.setData(0, Qt.UserRole, tag)
            child.setToolTip(0, _("Doppio clic per inserire"))
        self.itemDoubleClicked.connect(self._on_double)

    def _on_double(self, item: QTreeWidgetItem, _col: int) -> None:
        tag = item.data(0, Qt.UserRole)
        if tag:
            self.tagActivated.emit(tag)


# --------------------------------------------------------------------------- #
#  Pannello "Aggiungi metodo"                                                  #
# --------------------------------------------------------------------------- #
class AddMethodPanel(QWidget):
    addRequested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setSpacing(4)
        grid.setSpacing(3)
        for i, cls in enumerate(methods_in_order()):
            btn = QPushButton(_(cls.SHORT or cls.LABEL))
            btn.setObjectName("MethodButton")
            btn.setToolTip(f"{cls.NUMBER}. {_(cls.LABEL)}\n{_(cls.DESCRIPTION)}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, t=cls.TYPE: self.addRequested.emit(t))
            grid.addWidget(btn, i // 2, i % 2)


# --------------------------------------------------------------------------- #
#  Dialog cronologia / log di rollback                                         #
# --------------------------------------------------------------------------- #
class HistoryDialog(QDialog):
    """Elenco dei log: permette di annullare un batch specifico."""

    def __init__(self, logs, logs_path: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_("Cronologia rinomine"))
        self.resize(720, 400)
        self.selected = None
        self._logs = logs
        lay = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_("Data"), _("Tipo"), _("Modalità"), _("Elementi"), _("Stato"),
                                   _("Annullato")])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        for log in logs:
            kind = _("Batch") if log.kind != "undo" else _("Annullamento")
            item = QTreeWidgetItem([log.created.replace("T", " ")[:19], kind, log.mode, str(log.count),
                                    log.status, _("Sì") if log.undone else ""])
            self.tree.addTopLevelItem(item)
        for c in range(6):
            self.tree.resizeColumnToContents(c)
        lay.addWidget(self.tree)
        hint = QLabel(_("Cartella dei log: {path}").format(path=logs_path))
        hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(hint)
        buttons = QDialogButtonBox()
        self.undo_btn = buttons.addButton(_("Annulla batch selezionato"), QDialogButtonBox.AcceptRole)
        open_btn = buttons.addButton(_("Apri cartella log"), QDialogButtonBox.ActionRole)
        buttons.addButton(QDialogButtonBox.Close)
        self.undo_btn.setEnabled(False)
        lay.addWidget(buttons)
        self.tree.currentItemChanged.connect(self._on_select)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(logs_path)))

    def _on_select(self, cur, _prev) -> None:
        idx = self.tree.indexOfTopLevelItem(cur) if cur else -1
        ok = 0 <= idx < len(self._logs) and self._logs[idx].kind != "undo" \
            and not self._logs[idx].undone
        self.undo_btn.setEnabled(ok)

    def _accept(self) -> None:
        idx = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        if 0 <= idx < len(self._logs):
            self.selected = self._logs[idx]
            self.accept()


def open_in_file_manager(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path)
                                                else os.path.dirname(path)))


ICON_SIZE = QSize(18, 18)


def glyph_icon(glyph: str, color: QColor, scale: float = 0.9, size: int = 32) -> QIcon:
    """Icona monocromatica da un carattere Unicode, nel colore del tema."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    font = QFont()
    font.setPixelSize(int(size * scale))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(color)
    painter.drawText(pix.rect(), Qt.AlignCenter, glyph)
    painter.end()
    return QIcon(pix)
