"""Finestra principale di FileShift."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QProcess, QSettings, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QTableView,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import __app_name__, __author__, __url__, __version__
from .core import i18n, rollback, scanner
from .core.i18n import N_, _, get_language, thousands
from .core.models import BATCH_MODE_LABELS, BATCH_MODES, ExecutionResult, ScanOptions
from .core.renamer import AnalysisStats, analyze, apply_results, build_operations, execute
from .core.rules import RuleChain, RuleError, make_rule
from .preview_model import (
    COL_DATE,
    COL_DEST,
    COL_INFO,
    COL_NAME,
    COL_NEW,
    COL_PATH,
    COL_SIZE,
    COL_STATUS,
    COL_TS,
    FILTERS,
    PreviewModel,
)
from .theme import MODE_LABELS, MODES, ThemeManager
from .widgets import (
    AddMethodPanel,
    HistoryDialog,
    RuleEditor,
    RuleListWidget,
    TagTree,
    glyph_icon,
    methods_in_order,
    open_in_file_manager,
    panel_header,
)
from .workers import Task, start_task

CHAIN_FILTER = N_("Catena FileShift (*.json);;Tutti i file (*)")


class MainWindow(QMainWindow):
    def __init__(self, theme: ThemeManager, settings: QSettings | None = None) -> None:
        super().__init__()
        self.theme = theme
        self.settings = settings or QSettings(__app_name__, __app_name__)
        self.items: list = []
        self.known_paths: set[str] = set()
        self.dir_entries: dict[str, set[str]] = {}
        self.chain = RuleChain()
        self.stats = AnalysisStats()
        self._items_version = 0
        self._compute_task: Task | None = None
        self._compute_again = False
        self._busy_task: Task | None = None
        self._rule_error = ""

        self.setWindowTitle(f"{__app_name__} {__version__}")
        self.setAcceptDrops(True)
        self.resize(1440, 900)

        self._autosave_timer = QTimer(self, singleShot=True)
        self._autosave_timer.timeout.connect(self._autosave_chain)
        self._preview_timer = QTimer(self, singleShot=True)
        self._preview_timer.timeout.connect(self.start_compute)
        self._filter_timer = QTimer(self, singleShot=True)
        self._filter_timer.timeout.connect(self._apply_filter)
        self._info_timer = QTimer(self, singleShot=True)
        self._info_timer.timeout.connect(self._apply_info_column)

        self._build_actions()
        self._build_toolbar()
        self._build_central()
        self._build_statusbar()
        self._restore_settings()

        theme.themeChanged.connect(self._on_theme_changed)
        self._on_theme_changed(theme.is_dark)
        self._update_status()
        QTimer.singleShot(0, self._check_interrupted_batches)

    # ================================================================== UI
    def _icon(self, sp: QStyle.StandardPixmap):
        return self.style().standardIcon(sp)

    def _build_actions(self) -> None:
        A = QAction
        self.act_add_files = A(self._icon(QStyle.SP_FileIcon), _("File"), self,
                               shortcut=QKeySequence("Ctrl+Shift+O"),
                               toolTip=_("Aggiungi file alla lista (Ctrl+Shift+O)"))
        self.act_add_folder = A(self._icon(QStyle.SP_DirIcon), _("Cartelle"), self,
                                shortcut=QKeySequence("Ctrl+O"),
                                toolTip=_("Aggiungi una cartella (scansione ricorsiva) (Ctrl+O)"))
        self.act_remove = A(self._icon(QStyle.SP_DialogDiscardButton), _("Rimuovi"), self,
                            shortcut=QKeySequence.Delete,
                            toolTip=_("Rimuovi dalla lista gli elementi selezionati (Canc)"))
        self.act_clear = A(self._icon(QStyle.SP_DialogResetButton), _("Svuota"), self,
                           toolTip=_("Svuota la lista dei file"))
        self.act_load_chain = A(self._icon(QStyle.SP_DialogOpenButton), _("Carica"), self,
                                toolTip=_("Importa una catena di metodi da JSON"))
        self.act_save_chain = A(self._icon(QStyle.SP_DialogSaveButton), _("Esporta"), self,
                                toolTip=_("Esporta la catena di metodi in JSON"))
        self.act_undo = A(_("Undo batch"), self,
                          shortcut=QKeySequence("Ctrl+Z"),
                          toolTip=_("Ripristina i nomi dell'ultima rinomina (Ctrl+Z)"))
        self.act_history = A(self._icon(QStyle.SP_FileDialogDetailedView), _("Cronologia"), self,
                             toolTip=_("Log di rollback e annullamento di un batch specifico"))
        self.act_refresh = A(self._icon(QStyle.SP_BrowserReload), _("Aggiorna"), self,
                             shortcut=QKeySequence("F5"), toolTip=_("Ricalcola l'anteprima (F5)"))
        self.act_about = A(self._icon(QStyle.SP_MessageBoxInformation), _("Info"), self)

        self.act_add_files.triggered.connect(self.on_add_files)
        self.act_add_folder.triggered.connect(self.on_add_folder)
        self.act_remove.triggered.connect(self.on_remove_selected)
        self.act_clear.triggered.connect(self.on_clear)
        self.act_load_chain.triggered.connect(self.on_load_chain)
        self.act_save_chain.triggered.connect(self.on_save_chain)
        self.act_undo.triggered.connect(self.on_undo_last)
        self.act_history.triggered.connect(self.on_history)
        self.act_refresh.triggered.connect(lambda: self.schedule_preview(0))
        self.act_about.triggered.connect(self.on_about)

        self.theme_group = QActionGroup(self)
        self.theme_actions: dict[str, QAction] = {}
        for mode in MODES:
            act = QAction(_(MODE_LABELS[mode]), self, checkable=True)
            act.setData(mode)
            self.theme_group.addAction(act)
            self.theme_actions[mode] = act
        self.theme_group.triggered.connect(self._on_theme_action)

    def _build_options_button(self) -> QToolButton:
        """Menu Opzioni: lingua, ripresa dell'ultima catena, catene recenti."""
        btn = QToolButton()
        btn.setText(_("Opzioni"))
        btn.setIcon(self._icon(QStyle.SP_FileDialogContentsView))
        btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        btn.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(btn)
        lang_menu = menu.addMenu(_("Lingua") + " / Language")
        self.lang_group = QActionGroup(self)
        current = self.settings.value("ui/language", "auto", str)
        for code, label in i18n.languages().items():
            cat = i18n.discover().get(code)
            if code == "auto":
                label = _(label)
            elif not cat.builtin:
                label = f"{label} ({i18n.coverage(code):.0%})"
            act = QAction(label, self, checkable=True)
            act.setData(code)
            act.setChecked(code == current)
            if cat is not None and not cat.builtin:
                authors = ", ".join(cat.authors) or "—"
                act.setToolTip(_("Traduttori: {names}").format(names=authors) + "\n"
                               + "\n".join(str(p) for p in cat.paths))
            self.lang_group.addAction(act)
            lang_menu.addAction(act)
        self.lang_group.triggered.connect(self._on_language_action)
        lang_menu.setToolTipsVisible(True)
        lang_menu.addSeparator()
        lang_menu.addAction(_("Nuova traduzione…"), self._new_translation)
        lang_menu.addAction(_("Apri la cartella delle traduzioni"), self._open_lang_dir)
        menu.addSeparator()
        self.act_restore_last = QAction(_("Riapri con l'ultima catena di metodi"), self,
                                        checkable=True)
        self.act_restore_last.setChecked(self.settings.value("rules/restore_last", True, bool))
        self.act_restore_last.toggled.connect(
            lambda v: self.settings.setValue("rules/restore_last", bool(v)))
        menu.addAction(self.act_restore_last)
        self.recent_menu = menu.addMenu(_("Catene usate di recente"))
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        btn.setMenu(menu)
        return btn

    def _build_toolbar(self) -> None:
        tb = QToolBar(_("Principale"), self)
        tb.setObjectName("MainToolbar")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        tb.addWidget(QLabel(_(" Aggiungi: ")))
        tb.addAction(self.act_add_files)
        tb.addAction(self.act_add_folder)
        tb.addSeparator()
        tb.addWidget(QLabel(_(" Lista: ")))
        tb.addAction(self.act_remove)
        tb.addAction(self.act_clear)
        tb.addAction(self.act_refresh)
        tb.addSeparator()
        tb.addAction(self.act_undo)
        tb.addAction(self.act_history)
        tb.addSeparator()
        theme_btn = QToolButton()
        theme_btn.setText(_("Tema"))
        theme_btn.setIcon(self._icon(QStyle.SP_DesktopIcon))
        theme_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        theme_btn.setPopupMode(QToolButton.InstantPopup)
        theme_menu = QMenu(theme_btn)
        theme_menu.addActions(list(self.theme_actions.values()))
        theme_btn.setMenu(theme_menu)
        tb.addWidget(theme_btn)
        tb.addWidget(self._build_options_button())
        tb.addAction(self.act_about)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.start_btn = QPushButton(_("Avvia rinomina"))
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setShortcut(QKeySequence("Ctrl+Return"))
        self.start_btn.setToolTip(_("Esegue la rinomina dei file con stato OK (Ctrl+Invio)"))
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self.on_start)
        tb.addWidget(self.start_btn)

    # ---------------------------------------------------------- pannello sinistro
    def _build_rules_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(6, 6, 4, 6)
        lay.setSpacing(6)
        lay.addWidget(panel_header(_("Metodi di rinomina")))

        bar = QHBoxLayout()
        bar.setSpacing(2)
        add_btn = QToolButton()
        add_btn.setText("＋")
        add_btn.setToolTip(_("Aggiungi metodo"))
        add_btn.setPopupMode(QToolButton.InstantPopup)
        add_menu = QMenu(add_btn)
        for cls in methods_in_order():
            act = add_menu.addAction(f"{cls.NUMBER}. {_(cls.LABEL)}")
            act.setToolTip(_(cls.DESCRIPTION))
            act.triggered.connect(lambda _c=False, t=cls.TYPE: self.add_rule(t))
        add_btn.setMenu(add_menu)
        bar.addWidget(add_btn)

        def tool(sp, tip, slot, text=""):
            b = QToolButton()
            if text:
                b.setText(text)
            elif sp is not None:
                b.setIcon(self._icon(sp))
            b.setToolTip(tip)
            b.clicked.connect(slot)
            bar.addWidget(b)
            return b

        tool(QStyle.SP_TrashIcon, _("Rimuovi metodo"), self.remove_rule)
        tool(None, _("Duplica metodo"), self.duplicate_rule, "⧉")
        self.btn_up = tool(None, _("Sposta su"), lambda: self.move_rule(-1))
        self.btn_down = tool(None, _("Sposta giù"), lambda: self.move_rule(1))
        bar.addSpacing(8)
        tool(QStyle.SP_DialogOpenButton, _("Importa catena (JSON)"), self.on_load_chain)
        tool(QStyle.SP_DialogSaveButton, _("Esporta catena (JSON)"), self.on_save_chain)
        tool(QStyle.SP_DialogResetButton, _("Rimuovi tutti i metodi"), self.clear_rules)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.rule_list = RuleListWidget()
        self.rule_list.setMinimumHeight(110)
        self.rule_list.currentRowChanged.connect(self._on_rule_selected)
        self.rule_list.ruleToggled.connect(lambda *_: self.schedule_preview())
        self.rule_list.rulesReordered.connect(self.schedule_preview)

        self.rule_editor = RuleEditor()
        self.rule_editor.changed.connect(self._on_rule_edited)
        editor_scroll = QScrollArea()
        editor_scroll.setObjectName("EditorScroll")
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setWidget(self.rule_editor)

        self.tag_tree = TagTree()
        self.tag_tree.tagActivated.connect(self._insert_tag)

        self.rule_error_label = QLabel()
        self.rule_error_label.setWordWrap(True)
        self.rule_error_label.setStyleSheet("color:#cf222e; font-weight:600;")
        self.rule_error_label.hide()
        self.rule_warning_label = QLabel()
        self.rule_warning_label.setWordWrap(True)
        self.rule_warning_label.setStyleSheet("color:#bc4c00; font-weight:600;")
        self.rule_warning_label.hide()

        self.editor_tabs = QTabWidget()
        self.editor_tabs.setDocumentMode(True)
        self.editor_tabs.addTab(editor_scroll, _("Impostazioni metodo"))
        self.editor_tabs.addTab(self.tag_tree, _("Tag"))

        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(self.rule_list)
        split.addWidget(self.editor_tabs)
        split.setSizes([150, 420])
        self.left_split = split
        lay.addWidget(split, 1)
        lay.addWidget(self.rule_error_label)
        lay.addWidget(self.rule_warning_label)
        lay.addWidget(panel_header(_("Aggiungi metodo")))
        self.add_panel = AddMethodPanel()
        self.add_panel.addRequested.connect(self.add_rule)
        lay.addWidget(self.add_panel)
        return panel

    # ------------------------------------------------------------ pannello destro
    def _build_files_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(4, 6, 6, 6)
        lay.setSpacing(6)

        scan_row = QHBoxLayout()
        scan_row.addWidget(QLabel(_("Estensioni:")))
        self.ext_edit = QLineEdit()
        self.ext_edit.setPlaceholderText(_("es. jpg, png, webp (vuoto = tutte)"))
        self.ext_edit.setToolTip(_("Estensioni da includere nelle prossime cartelle aggiunte"))
        scan_row.addWidget(self.ext_edit, 2)
        scan_row.addWidget(QLabel(_("Includi:")))
        self.include_edit = QLineEdit()
        self.include_edit.setPlaceholderText(_("pattern, es. IMG_*;*.webp"))
        scan_row.addWidget(self.include_edit, 2)
        scan_row.addWidget(QLabel(_("Escludi:")))
        self.exclude_edit = QLineEdit()
        self.exclude_edit.setPlaceholderText(_("es. *.tmp;Thumbs.db"))
        scan_row.addWidget(self.exclude_edit, 2)
        scan_row.addWidget(QLabel(_("Elementi:")))
        self.items_combo = QComboBox()
        for key, label in (("files", _("Solo file")), ("folders", _("Cartelle")),
                           ("both", _("File e cartelle"))):
            self.items_combo.addItem(label, key)
        self.items_combo.setToolTip(_("Cosa aggiungere quando si sceglie una cartella"))
        scan_row.addWidget(self.items_combo)
        self.recursive_chk = QCheckBox(_("Sottocartelle"))
        self.recursive_chk.setChecked(True)
        self.hidden_chk = QCheckBox(_("File nascosti"))
        scan_row.addWidget(self.recursive_chk)
        scan_row.addWidget(self.hidden_chk)
        lay.addLayout(scan_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(_("Modalità:")))
        self.mode_combo = QComboBox()
        for key in BATCH_MODES:
            self.mode_combo.addItem(_(BATCH_MODE_LABELS[key]), key)
        self.mode_combo.setToolTip(_("Rinomina sul posto, copia o sposta con il nuovo nome, oppure "
                                     "applica solo le date (metodo “Data/ora del file”)"))
        mode_row.addWidget(self.mode_combo)
        self.dest_label = QLabel(_("Destinazione:"))
        mode_row.addWidget(self.dest_label)
        self.dest_edit = QLineEdit()
        self.dest_edit.setPlaceholderText(_("Cartella di destinazione per Copia/Sposta"))
        self.dest_edit.setClearButtonEnabled(True)
        mode_row.addWidget(self.dest_edit, 3)
        self.dest_btn = QToolButton()
        self.dest_btn.setText("…")
        self.dest_btn.setToolTip(_("Scegli cartella di destinazione"))
        self.dest_btn.clicked.connect(self._browse_dest)
        mode_row.addWidget(self.dest_btn)
        self.keep_structure_chk = QCheckBox(_("Mantieni sottocartelle"))
        self.keep_structure_chk.setToolTip(
            _("Ricrea nella destinazione la struttura relativa alla cartella aggiunta"))
        mode_row.addWidget(self.keep_structure_chk)
        mode_row.addSpacing(12)
        mode_row.addWidget(QLabel(_("Colonna Info:")))
        self.info_edit = QLineEdit()
        self.info_edit.setPlaceholderText(_("tag da ispezionare, es. <EXIF:Model> <Video:Duration>"))
        self.info_edit.setToolTip(_("Mostra un tag per ogni file. I metadati vengono letti solo "
                                    "per le righe visibili (lazy) e messi in cache."))
        self.info_edit.setClearButtonEnabled(True)
        mode_row.addWidget(self.info_edit, 2)
        lay.addLayout(mode_row)

        filter_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(_("Cerca in nome, nuovo nome o percorso…  (Ctrl+F)"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._filter_timer.start(200))
        find = QAction(self)
        find.setShortcut(QKeySequence.Find)
        find.triggered.connect(lambda: (self.search_edit.setFocus(), self.search_edit.selectAll()))
        self.addAction(find)
        filter_row.addWidget(self.search_edit, 3)
        filter_row.addWidget(QLabel(_("Mostra:")))
        self.status_combo = QComboBox()
        for key, label in FILTERS.items():
            self.status_combo.addItem(_(label), key)
        self.status_combo.currentIndexChanged.connect(lambda _i: self._apply_filter())
        filter_row.addWidget(self.status_combo)
        filter_row.addSpacing(12)
        filter_row.addWidget(QLabel(_("Collisioni:")))
        self.collision_combo = QComboBox()
        self.collision_combo.addItem(_("Segnala e salta"), "skip")
        self.collision_combo.addItem(_("Aggiungi suffisso (2), (3)…"), "suffix")
        self.collision_combo.currentIndexChanged.connect(lambda _i: self.schedule_preview(0))
        filter_row.addWidget(self.collision_combo)
        lay.addLayout(filter_row)

        self.model = PreviewModel(self)
        self.model.enabledToggled.connect(self.schedule_preview)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1, Qt.AscendingOrder)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        vh = self.table.verticalHeader()
        vh.setVisible(False)
        vh.setSectionResizeMode(QHeaderView.Fixed)   # essenziale per 50k righe
        vh.setDefaultSectionSize(24)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        hh.setHighlightSections(False)
        hh.setSectionsMovable(True)
        for col, width in ((COL_NAME, 240), (COL_NEW, 270), (COL_STATUS, 150), (COL_INFO, 160),
                           (COL_TS, 150), (COL_PATH, 280), (COL_DEST, 240), (COL_SIZE, 85),
                           (COL_DATE, 125)):
            self.table.setColumnWidth(col, width)
        lay.addWidget(self.table, 1)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.dest_edit.textChanged.connect(lambda _t: self.schedule_preview(250))
        self.keep_structure_chk.toggled.connect(lambda _v: self.schedule_preview(0))
        self.info_edit.textChanged.connect(lambda _t: self._info_timer.start(300))

        self.empty_hint = QLabel(_("Trascina qui file o cartelle, oppure usa “Cartelle” / “File” "
                                   "nella barra in alto."))
        self.empty_hint.setAlignment(Qt.AlignCenter)
        self.empty_hint.setStyleSheet("color: palette(placeholder-text); padding: 4px;")
        lay.addWidget(self.empty_hint)
        return panel

    def _build_central(self) -> None:
        self.main_split = QSplitter(Qt.Horizontal)
        self.main_split.addWidget(self._build_rules_panel())
        self.main_split.addWidget(self._build_files_panel())
        self.main_split.setStretchFactor(0, 0)
        self.main_split.setStretchFactor(1, 1)
        self.main_split.setSizes([400, 1040])
        self.setCentralWidget(self.main_split)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        self.lbl_items = QLabel(_("0 elementi"))
        self.lbl_rename = QLabel()
        self.lbl_problems = QLabel()
        self.lbl_state = QLabel(_("Stato: {state}").format(state=_("pronto")))
        self.lbl_msg = QLabel()
        self.lbl_msg.setStyleSheet("color: palette(link);")
        for w in (self.lbl_items, self.lbl_rename, self.lbl_problems, self.lbl_state):
            sb.addWidget(w)
        sb.addWidget(self.lbl_msg, 1)
        self._msg_timer = QTimer(self, singleShot=True)
        self._msg_timer.timeout.connect(self.lbl_msg.clear)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(260)
        self.progress.setTextVisible(True)
        self.progress.hide()
        self.cancel_btn = QPushButton(_("Annulla"))
        self.cancel_btn.hide()
        self.cancel_btn.clicked.connect(self.on_cancel_task)
        sb.addPermanentWidget(self.progress)
        sb.addPermanentWidget(self.cancel_btn)
        self.lbl_mode = QLabel("Portable" if rollback.is_portable() else "")
        sb.addPermanentWidget(self.lbl_mode)
        # contatore della sessione corrente, in basso a destra
        self.session_counts = {"rename": 0, "move": 0, "copy": 0, "timestamps": 0, "undo": 0}
        self.lbl_session = QLabel()
        self.lbl_session.setObjectName("SessionCounter")
        self.lbl_session.setStyleSheet("font-weight: 600; padding: 0 8px;")
        sb.addPermanentWidget(self.lbl_session)
        self._update_session_counter()

    def notify(self, text: str, ms: int = 5000) -> None:
        """Messaggio temporaneo nella barra di stato (non nasconde i contatori)."""
        self.lbl_msg.setText(text)
        self._msg_timer.start(ms)

    # ============================================================ impostazioni
    def _restore_settings(self) -> None:
        s = self.settings
        geo = s.value("window/geometry")
        if isinstance(geo, QByteArray):
            self.restoreGeometry(geo)
        split = s.value("window/split")
        if isinstance(split, QByteArray):
            self.main_split.restoreState(split)
        self.ext_edit.setText(s.value("scan/extensions", "", str))
        self.include_edit.setText(s.value("scan/include", "", str))
        self.exclude_edit.setText(s.value("scan/exclude", "", str))
        self.recursive_chk.setChecked(s.value("scan/recursive", True, bool))
        self.hidden_chk.setChecked(s.value("scan/hidden", False, bool))
        self.items_combo.setCurrentIndex(max(0, self.items_combo.findData(
            s.value("scan/items", "files", str))))
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(
            s.value("batch/mode", "rename", str))))
        self.dest_edit.setText(s.value("batch/dest", "", str))
        self.keep_structure_chk.setChecked(s.value("batch/keep_structure", False, bool))
        self.info_edit.setText(s.value("ui/info_column", "", str))
        self._on_mode_changed()
        self._apply_info_column()
        idx = self.collision_combo.findData(s.value("rename/collision", "skip", str))
        self.collision_combo.setCurrentIndex(max(0, idx))
        chain_json = s.value("rules/chain", "", str) if s.value("rules/restore_last", True, bool) \
            else ""
        chain = RuleChain()
        if chain_json:
            try:
                chain = RuleChain.from_json(chain_json)
            except RuleError:
                chain = RuleChain()
        self.set_chain(chain)
        selected = s.value("rules/selected", 0, int)
        if 0 <= selected < len(chain.rules):
            self.rule_list.setCurrentRow(selected)
        self.theme_actions[self.theme.mode].setChecked(True)

    def _save_settings(self) -> None:
        s = self.settings
        s.setValue("window/geometry", self.saveGeometry())
        s.setValue("window/split", self.main_split.saveState())
        s.setValue("scan/extensions", self.ext_edit.text())
        s.setValue("scan/include", self.include_edit.text())
        s.setValue("scan/exclude", self.exclude_edit.text())
        s.setValue("scan/recursive", self.recursive_chk.isChecked())
        s.setValue("scan/hidden", self.hidden_chk.isChecked())
        s.setValue("scan/items", self.items_combo.currentData())
        s.setValue("batch/mode", self.mode)
        s.setValue("batch/dest", self.dest_edit.text())
        s.setValue("batch/keep_structure", self.keep_structure_chk.isChecked())
        s.setValue("ui/info_column", self.info_edit.text())
        s.setValue("rename/collision", self.collision_combo.currentData())
        s.setValue("rules/chain", self.chain.to_json())
        s.setValue("rules/selected", self.rule_list.currentRow())
        s.setValue("ui/theme", self.theme.mode)
        s.sync()

    def closeEvent(self, event) -> None:
        if self._busy_task is not None:
            if QMessageBox.question(self, __app_name__,
                                    _("È in corso un'operazione. Annullarla e uscire?")) \
                    != QMessageBox.Yes:
                event.ignore()
                return
            self._busy_task.cancel()
            if self._busy_task.thread is not None:
                self._busy_task.thread.wait(30000)
        if self._compute_task is not None:
            self._compute_task.cancel()
            if self._compute_task.thread is not None:
                self._compute_task.thread.wait(5000)
        self._save_settings()
        super().closeEvent(event)

    # ================================================================ tema
    def _on_theme_action(self, act: QAction) -> None:
        self.theme.set_mode(act.data())
        self.settings.setValue("ui/theme", self.theme.mode)

    def _on_theme_changed(self, dark: bool) -> None:
        self.model.set_dark(dark)
        color = self.palette().color(self.palette().ColorRole.WindowText)
        self.act_undo.setIcon(glyph_icon("↶", color))
        self.btn_up.setIcon(glyph_icon("▲", color, 0.62))
        self.btn_down.setIcon(glyph_icon("▼", color, 0.62))

    # ================================================================ regole
    def set_chain(self, chain: RuleChain) -> None:
        self.chain = chain
        self.rule_list.set_rules(self.chain.rules)
        if not self.chain.rules:
            self.rule_editor.set_rule(None)
        self.schedule_preview(0)

    def _current_rule_index(self) -> int:
        return self.rule_list.currentRow()

    def _on_rule_selected(self, row: int) -> None:
        rule = self.chain.rules[row] if 0 <= row < len(self.chain.rules) else None
        self.rule_editor.set_rule(rule)
        self.editor_tabs.setTabEnabled(1, self.rule_editor.has_template)

    def _on_rule_edited(self) -> None:
        self.rule_list.refresh_texts()
        self.schedule_preview()

    def _insert_tag(self, tag: str) -> None:
        if not self.rule_editor.insert_tag(tag):
            self.notify(_("Seleziona un metodo con un campo che accetta tag "
                          "(es. “Nuovo nome” o “Inserisci”)."), 4000)

    def add_rule(self, rule_type: str) -> None:
        rule = make_rule(rule_type)
        row = self._current_rule_index()
        pos = row + 1 if row >= 0 else len(self.chain.rules)
        self.chain.rules.insert(pos, rule)
        self.rule_list.set_rules(self.chain.rules, select=pos)
        self.schedule_preview()

    def remove_rule(self) -> None:
        row = self._current_rule_index()
        if 0 <= row < len(self.chain.rules):
            del self.chain.rules[row]
            self.rule_list.set_rules(self.chain.rules, select=max(0, row - 1))
            if not self.chain.rules:
                self.rule_editor.set_rule(None)
            self.schedule_preview()

    def duplicate_rule(self) -> None:
        row = self._current_rule_index()
        if 0 <= row < len(self.chain.rules):
            self.chain.rules.insert(row + 1, self.chain.rules[row].copy())
            self.rule_list.set_rules(self.chain.rules, select=row + 1)
            self.schedule_preview()

    def move_rule(self, delta: int) -> None:
        row = self._current_rule_index()
        new = row + delta
        rules = self.chain.rules
        if 0 <= row < len(rules) and 0 <= new < len(rules):
            rules[row], rules[new] = rules[new], rules[row]
            self.rule_list.set_rules(rules, select=new)
            self.schedule_preview()

    def clear_rules(self) -> None:
        if self.chain.rules and QMessageBox.question(
                self, __app_name__, _("Rimuovere tutti i metodi?")) == QMessageBox.Yes:
            self.set_chain(RuleChain())

    def on_load_chain(self) -> None:
        start = self.settings.value("paths/chains", str(Path.home()), str)
        path, _flt = QFileDialog.getOpenFileName(self, _("Importa catena"), start, _(CHAIN_FILTER))
        if not path:
            return
        try:
            self.set_chain(RuleChain.load(path))
            self.settings.setValue("paths/chains", os.path.dirname(path))
            self.notify(_("Catena caricata: {name}").format(name=os.path.basename(path)), 4000)
        except (OSError, RuleError) as exc:
            QMessageBox.warning(self, __app_name__,
                                _("Impossibile caricare la catena:\n{error}").format(error=exc))

    def on_save_chain(self) -> None:
        start = self.settings.value("paths/chains", str(Path.home()), str)
        path, _flt = QFileDialog.getSaveFileName(self, _("Esporta catena"),
                                              os.path.join(start, _("catena") + ".json"),
                                                 _(CHAIN_FILTER))
        if not path:
            return
        try:
            self.chain.save(path)
            self.settings.setValue("paths/chains", os.path.dirname(path))
            self.notify(_("Catena salvata: {path}").format(path=path), 4000)
        except OSError as exc:
            QMessageBox.warning(self, __app_name__, _("Impossibile salvare:\n{error}").format(error=exc))

    # ============================================================ modalità
    @property
    def mode(self) -> str:
        return self.mode_combo.currentData() or "rename"

    def _on_mode_changed(self, *_args) -> None:
        mode = self.mode
        relocates = mode in ("copy", "move")
        for w in (self.dest_label, self.dest_edit, self.dest_btn, self.keep_structure_chk):
            w.setVisible(relocates)
        self.table.setColumnHidden(COL_DEST, not relocates)
        self.start_btn.setText({"rename": _("Avvia rinomina"), "copy": _("Avvia copia"),
                                "move": _("Avvia spostamento"),
                                "timestamps": _("Applica date")}[mode])
        self.schedule_preview(0)

    def _browse_dest(self) -> None:
        start = self.dest_edit.text() or self.settings.value("paths/last", str(Path.home()), str)
        folder = QFileDialog.getExistingDirectory(self, _("Cartella di destinazione"), start)
        if folder:
            self.dest_edit.setText(folder)

    def _apply_info_column(self) -> None:
        text = self.info_edit.text()
        self.model.set_info_template(text)
        self.table.setColumnHidden(COL_INFO, not text.strip())

    def _update_ts_column(self) -> None:
        show = self.chain.sets_timestamps or any(it.ts_new for it in self.items[:5000])
        self.table.setColumnHidden(COL_TS, not show)

    # ============================================================ anteprima
    def schedule_preview(self, delay: int = 150) -> None:
        self._preview_timer.start(delay)
        self._autosave_timer.start(800)

    # ======================================================= ultima catena
    def _autosave_chain(self) -> None:
        """Salva subito la catena: sopravvive anche a una chiusura imprevista."""
        self.settings.setValue("rules/chain", self.chain.to_json())
        self.settings.setValue("rules/selected", self.rule_list.currentRow())

    def _remember_chain(self) -> None:
        """Aggiunge la catena eseguita all'elenco "Catene usate di recente"."""
        if not self.chain.rules:
            return
        data = self.chain.to_dict()
        recent = self._recent_chains()
        recent = [r for r in recent if r.get("chain", {}).get("rules") != data["rules"]]
        recent.insert(0, {"date": datetime.now().isoformat(timespec="minutes"), "chain": data})
        self.settings.setValue("rules/recent", json.dumps(recent[:10], ensure_ascii=False))

    def _recent_chains(self) -> list[dict]:
        try:
            value = json.loads(self.settings.value("rules/recent", "[]", str) or "[]")
            return value if isinstance(value, list) else []
        except (ValueError, TypeError):
            return []

    def _fill_recent_menu(self) -> None:
        menu = self.recent_menu
        menu.clear()
        recent = self._recent_chains()
        if not recent:
            empty = menu.addAction(_("(nessuna catena eseguita)"))
            empty.setEnabled(False)
            return
        for entry in recent:
            try:
                chain = RuleChain.from_dict(entry["chain"])
            except (RuleError, KeyError, TypeError):
                continue
            summary = " → ".join(r.describe() for r in chain.rules[:3])
            if len(chain.rules) > 3:
                summary += " …"
            when = entry.get("date", "").replace("T", " ")
            act = menu.addAction(f"{when}  ·  {summary[:90]}")
            act.setToolTip("\n".join(f"{i}. {r.describe()}" for i, r in enumerate(chain.rules, 1)))
            act.triggered.connect(lambda _c=False, c=chain: self._load_recent(c))
        menu.addSeparator()
        menu.addAction(_("Svuota elenco"), lambda: self.settings.setValue("rules/recent", "[]"))

    def _load_recent(self, chain: RuleChain) -> None:
        self.set_chain(chain.copy())
        self.notify(_("Catena ripristinata ({n} metodi)").format(n=len(chain.rules)), 4000)

    # ============================================================ lingua
    def _on_language_action(self, act: QAction) -> None:
        code = act.data()
        self.settings.setValue("ui/language", code)
        self.settings.sync()
        from .core.i18n import resolve
        if resolve(code) == get_language():
            return
        answer = QMessageBox.question(
            self, __app_name__,
            _("La lingua verrà applicata al riavvio. Riavviare ora?") + "\n\n"
            "The language will be applied after a restart. Restart now?")
        if answer == QMessageBox.Yes:
            self.restart_app()

    def _open_lang_dir(self) -> None:
        folder = i18n.user_lang_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _new_translation(self) -> None:
        code, ok = QInputDialog.getText(
            self, _("Nuova traduzione"),
            _("Codice della lingua (es. fr, de, es, pt_BR).\n"
              "Verrà creato un file con i testi inglesi da tradurre."))
        if not ok or not code.strip():
            return
        try:
            path = i18n.create_template(code)
        except (i18n.CatalogError, OSError) as exc:
            QMessageBox.warning(self, __app_name__, str(exc))
            return
        QMessageBox.information(
            self, __app_name__,
            _("Creato:\n{path}\n\nTraduci i valori di \"strings\" con un editor di testo, "
              "poi riavvia FileShift e scegli la lingua dal menu.").format(path=path))
        self._open_lang_dir()

    def restart_app(self) -> None:
        if self._busy_task is not None:
            return
        self._save_settings()
        if getattr(sys, "frozen", False) or "__compiled__" in globals():
            program, args = sys.executable, sys.argv[1:]
        else:
            program, args = sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:]
        if QProcess.startDetached(program, args):
            from PySide6.QtWidgets import QApplication
            QApplication.instance().quit()

    @Slot()
    def start_compute(self) -> None:
        if self._busy_task is not None:
            return
        if self._compute_task is not None:
            self._compute_task.cancel()
            self._compute_again = True
            return
        if not self.items:
            self._set_rule_error("")
            self._update_status()
            return
        task = Task(_compute_job, self.chain.copy(), list(self.items), self._items_version,
                    name="preview")
        task.succeeded.connect(self._on_compute_done)
        task.failed.connect(self._on_compute_failed)
        task.progress.connect(self._on_compute_progress)
        task.done.connect(self._on_compute_finished)
        self._compute_task = start_task(task, self)

    @Slot(int, int, str)
    def _on_compute_progress(self, done: int, total: int, _text: str) -> None:
        if total and done < total:
            self.lbl_state.setText(_("Stato: anteprima {pct}%").format(pct=done * 100 // total))

    @Slot(object)
    def _on_compute_done(self, result) -> None:
        version, items, computed = result
        if computed is None or version != self._items_version:
            return
        mode = self.mode
        if mode in ("copy", "move") and not self.dest_edit.text().strip():
            self._set_rule_error(_("Scegli una cartella di destinazione per Copia/Sposta"))
        elif mode == "timestamps" and not self.chain.sets_timestamps:
            self._set_rule_error(_("La modalità “Solo data/ora” richiede il metodo "
                                   "“Data/ora del file”"))
        else:
            self._set_rule_error("")
        self.stats = analyze(items, computed.names, self.dir_entries,
                             self.collision_combo.currentData() or "skip", mode=mode,
                             dest_dir=self.dest_edit.text().strip(),
                             keep_structure=self.keep_structure_chk.isChecked(),
                             timestamps=computed.timestamps, item_errors=computed.errors)
        self._set_rule_warning(" · ".join(computed.warnings))
        self._update_ts_column()
        self.model.refilter()
        self._update_status()

    @Slot(str)
    def _on_compute_failed(self, message: str) -> None:
        msg = message.split(":", 1)[1].strip() if message.startswith("RuleError") else message
        self._set_rule_error(msg)
        self._update_status()

    @Slot()
    def _on_compute_finished(self) -> None:
        self._compute_task = None
        if self._compute_again:
            self._compute_again = False
            self.start_compute()

    def _set_rule_warning(self, msg: str) -> None:
        self.rule_warning_label.setText(f"⚠ {msg}" if msg else "")
        self.rule_warning_label.setVisible(bool(msg))

    def _set_rule_error(self, msg: str) -> None:
        self._rule_error = msg
        self.rule_error_label.setText(f"⚠ {msg}" if msg else "")
        self.rule_error_label.setVisible(bool(msg))

    def _apply_filter(self) -> None:
        self.model.set_filter(self.search_edit.text(), self.status_combo.currentData())
        self._update_status()

    def _update_status(self) -> None:
        n = len(self.items)
        shown = self.model.rowCount()
        txt = _("{n} elementi").format(n=thousands(n))
        if shown != n:
            txt += _(" ({n} visibili)").format(n=thousands(shown))
        self.lbl_items.setText(txt)
        st = self.stats if n else AnalysisStats()
        verb = {"rename": _("Da rinominare"), "copy": _("Da copiare"), "move": _("Da spostare"),
                "timestamps": _("Date da applicare")}[self.mode]
        self.lbl_rename.setText(f"{verb}: {thousands(st.to_rename)}")
        problems = st.problems
        self.lbl_problems.setText(_("Collisioni: {c}  ·  Errori: {e}").format(
            c=st.collisions, e=st.invalid + st.errors))
        self.lbl_problems.setStyleSheet("color:#cf222e;" if problems else "")
        if self._busy_task is None:
            state = _("errore nelle regole") if self._rule_error else (
                _("attenzione") if problems else "OK")
            self.lbl_state.setText(_("Stato: {state}").format(state=state))
        self.empty_hint.setVisible(n == 0)
        self.start_btn.setEnabled(self._busy_task is None and st.to_rename > 0
                                  and not self._rule_error)

    # ============================================================ file / scansione
    def _scan_options(self) -> ScanOptions:
        exts = tuple(e.strip().lstrip(".") for e in
                     self.ext_edit.text().replace(";", ",").split(",") if e.strip())
        return ScanOptions(recursive=self.recursive_chk.isChecked(), extensions=exts,
                           include_pattern=self.include_edit.text(),
                           exclude_pattern=self.exclude_edit.text(),
                           include_hidden=self.hidden_chk.isChecked(),
                           item_types=self.items_combo.currentData() or "files")

    def on_add_folder(self) -> None:
        start = self.settings.value("paths/last", str(Path.home()), str)
        folder = QFileDialog.getExistingDirectory(self, _("Aggiungi cartella"), start)
        if folder:
            self.settings.setValue("paths/last", folder)
            self.add_paths([folder])

    def on_add_files(self) -> None:
        start = self.settings.value("paths/last", str(Path.home()), str)
        files, _flt = QFileDialog.getOpenFileNames(self, _("Aggiungi file"), start)
        if files:
            self.settings.setValue("paths/last", os.path.dirname(files[0]))
            self.add_paths(files)

    def add_paths(self, paths: list[str], wait: bool = False) -> None:
        """Aggiunge file/cartelle. ``wait=True`` esegue in modo sincrono (script/test)."""
        if self._busy_task is not None or not paths:
            return
        opts = self._scan_options()
        if wait:
            self._on_scan_done(_scan_job(paths, opts, set(self.known_paths),
                                         report=lambda *a: None, is_cancelled=lambda: False))
            return
        task = Task(_scan_job, paths, opts, set(self.known_paths), name="scan")
        task.succeeded.connect(self._on_scan_done)
        self._run_busy(task, _("Scansione…"), indeterminate=True)

    @Slot(object)
    def _on_scan_done(self, result) -> None:
        res, known = result
        self.known_paths = known
        self.dir_entries.update(res.dir_entries)
        self.items.extend(res.items)
        self._items_version += 1
        self.model.set_items(self.items)
        msg = _("Aggiunti {n} file").format(n=thousands(len(res.items)))
        if res.cancelled:
            msg += _(" (scansione annullata)")
        if res.errors:
            msg += _(" — {n} percorsi non leggibili").format(n=len(res.errors))
        self.notify(msg, 6000)
        self.schedule_preview(0)

    def on_remove_selected(self) -> None:
        if self._busy_task is not None:
            return
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not rows:
            return
        for r in rows:
            it = self.model.item_at(r)
            if it is not None:
                self.known_paths.discard(it.path)
        self.model.remove_items(rows)
        self._items_version += 1
        self.schedule_preview(0)

    def on_clear(self) -> None:
        if self._busy_task is not None:
            return
        self.items.clear()
        self.known_paths.clear()
        self.dir_entries.clear()
        self._items_version += 1
        self.model.set_items(self.items)
        self.stats = AnalysisStats()
        self._update_status()

    def _table_menu(self, pos) -> None:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if not rows:
            return
        menu = QMenu(self)
        menu.addAction(_("Includi nella rinomina"), lambda: self.model.set_enabled(rows, True))
        menu.addAction(_("Escludi dalla rinomina"), lambda: self.model.set_enabled(rows, False))
        menu.addSeparator()
        menu.addAction(_("Rimuovi dalla lista"), self.on_remove_selected)
        it = self.model.item_at(rows[0])
        if it is not None:
            menu.addSeparator()
            menu.addAction(_("Apri cartella"), lambda: open_in_file_manager(it.directory))
            menu.addAction(_("Copia percorso"),
                           lambda: QGuiApplication.clipboard().setText(it.path))
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths)
            event.acceptProposedAction()

    # ============================================================ esecuzione
    def on_start(self) -> None:
        if self._busy_task is not None or self._compute_task is not None \
                or self._preview_timer.isActive():
            self.notify(_("Attendi il completamento dell'anteprima…"), 3000)
            return
        if self._rule_error:
            QMessageBox.warning(self, __app_name__, self._rule_error)
            return
        mode = self.mode
        ops = build_operations(self.items, mode)
        if not ops:
            QMessageBox.information(self, __app_name__, _("Nessun elemento da elaborare."))
            return
        n = thousands(len(ops))
        dest = self.dest_edit.text()
        text = {"rename": _("Rinominare {n} elementi?").format(n=n),
                "copy": _("Copiare {n} elementi in {dest}?").format(n=n, dest=dest),
                "move": _("Spostare {n} elementi in {dest}?").format(n=n, dest=dest),
                "timestamps": _("Applicare le nuove date a {n} elementi?").format(n=n)}[mode]
        if self.chain.sets_timestamps and mode != "timestamps":
            text += "\n" + _("Verranno applicate anche le nuove date.")
        if self.stats.problems:
            text += "\n\n" + _("{n} elementi con collisioni o errori verranno saltati.").format(
                n=thousands(self.stats.problems))
        text += "\n\n" + _("Verrà creato un log per poter annullare l'operazione.")
        if QMessageBox.question(self, __app_name__, text) != QMessageBox.Yes:
            return
        self._remember_chain()
        self._autosave_chain()
        task = Task(_rename_job, ops, mode, name="rename")
        task.succeeded.connect(self._on_rename_done)
        self._run_busy(task, _("Esecuzione in corso…"))

    @Slot(object)
    def _on_rename_done(self, result) -> None:
        for op in result.completed:
            self.session_counts[op.mode] = self.session_counts.get(op.mode, 0) + 1
        self._update_session_counter()
        self._finish_execution(result, _("Completati"))

    @property
    def session_renamed(self) -> int:
        """File che hanno ricevuto un nuovo nome in questa sessione (rinominati, spostati, copiati)."""
        c = self.session_counts
        return c["rename"] + c["move"] + c["copy"]

    def _update_session_counter(self) -> None:
        c = self.session_counts
        self.lbl_session.setText(_("Rinominati in questa sessione: {n}").format(
            n=thousands(self.session_renamed)))
        self.lbl_session.setToolTip("\n".join((
            _("Rinominati: {n}").format(n=thousands(c["rename"])),
            _("Spostati: {n}").format(n=thousands(c["move"])),
            _("Copiati: {n}").format(n=thousands(c["copy"])),
            _("Date aggiornate: {n}").format(n=thousands(c["timestamps"])),
            _("Operazioni annullate (Undo): {n}").format(n=thousands(c["undo"])))))

    def on_undo_last(self) -> None:
        if self._busy_task is not None:
            return
        log = rollback.last_undoable()
        if log is None:
            QMessageBox.information(self, __app_name__, _("Non ci sono batch da annullare."))
            return
        self._confirm_undo(log)

    def on_history(self) -> None:
        if self._busy_task is not None:
            return
        logs = rollback.list_logs()
        dlg = HistoryDialog(logs, str(rollback.logs_dir()), self)
        if dlg.exec() and dlg.selected is not None:
            self._confirm_undo(dlg.selected)

    def _confirm_undo(self, log) -> None:
        when = log.created.replace("T", " ")[:19]
        text = _("Annullare il batch del {when} ({mode}, {n} operazioni)?").format(
            when=when, mode=log.mode, n=thousands(log.count))
        if log.copies:
            text += "\n\n" + _("Attenzione: verranno eliminate le {n} copie create.").format(
                n=log.copies)
        if QMessageBox.question(self, __app_name__, text) != QMessageBox.Yes:
            return
        task = Task(_undo_job, log, name="undo")
        task.succeeded.connect(self._on_undo_done)
        self._run_busy(task, _("Ripristino in corso…"))

    @Slot(object)
    def _on_undo_done(self, result) -> None:
        self.session_counts["undo"] += result.done
        self._update_session_counter()
        self._finish_execution(result, _("Ripristinati"))

    def _finish_execution(self, result, verb: str) -> None:
        apply_results(self.items, result, self.dir_entries)
        self.known_paths = {it.path for it in self.items}
        self._items_version += 1
        self.model.refilter()
        msg = _("{verb} {done} di {total}").format(verb=verb, done=thousands(result.done),
                                                   total=thousands(result.total))
        if result.warnings:
            msg += " — " + "; ".join(result.warnings)
        if result.cancelled:
            msg += _(" — operazione annullata")
        self.notify(msg, 10000)
        if result.errors:
            details = "\n".join(f"• {p}: {e}" for p, e in result.errors[:25])
            more = len(result.errors) - 25
            if more > 0:
                details += "\n" + _("… e altri {n}").format(n=more)
            box = QMessageBox(QMessageBox.Warning, __app_name__,
                              f"{msg}.\n" + _("{n} errori.").format(n=len(result.errors)),
                              parent=self)
            box.setDetailedText(details)
            box.exec()
        # gli stati "Rinominato"/"Fallito" restano visibili fino alla prossima modifica
        self.stats = AnalysisStats(total=len(self.items), errors=len(result.errors))
        self._update_status()

    # =========================================================== task occupati
    def _run_busy(self, task: Task, label: str, indeterminate: bool = False) -> None:
        self._busy_task = task
        self._set_ui_enabled(False)
        self.lbl_state.setText(_("Stato: {state}").format(state=label))
        self.progress.setRange(0, 0 if indeterminate else 100)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        self.progress.show()
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.show()
        task.progress.connect(self._on_busy_progress)
        task.failed.connect(self._on_busy_failed)
        task.done.connect(self._on_busy_done)
        start_task(task, self)

    @Slot(int, int, str)
    def _on_busy_progress(self, done: int, total: int, text: str) -> None:
        if total <= 0:
            self.progress.setRange(0, 0)
            self.lbl_state.setText(_("Stato: scansione… {n} file").format(n=thousands(done)))
            if text:
                self.progress.setToolTip(text)
            return
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        self.progress.setFormat(f"{thousands(done)} / {thousands(total)}")

    @Slot(str)
    def _on_busy_failed(self, message: str) -> None:
        QMessageBox.critical(self, __app_name__, _("Errore imprevisto:\n{error}").format(error=message))

    @Slot()
    def _on_busy_done(self) -> None:
        self._busy_task = None
        self.progress.hide()
        self.cancel_btn.hide()
        self._set_ui_enabled(True)
        self._update_status()

    def on_cancel_task(self) -> None:
        if self._busy_task is not None:
            self._busy_task.cancel()
            self.cancel_btn.setEnabled(False)
            self.lbl_state.setText(_("Stato: {state}").format(state=_("annullamento…")))

    def _set_ui_enabled(self, enabled: bool) -> None:
        for act in (self.act_add_files, self.act_add_folder, self.act_remove, self.act_clear,
                    self.act_undo, self.act_history, self.act_load_chain, self.act_refresh):
            act.setEnabled(enabled)
        self.main_split.widget(0).setEnabled(enabled)
        self.table.setEnabled(enabled)
        self.start_btn.setEnabled(enabled)
        self.setAcceptDrops(enabled)

    # ======================================================= batch interrotti
    def _check_interrupted_batches(self) -> None:
        try:
            journals = rollback.incomplete_journals()
        except OSError:
            return
        for path in journals:
            _header, ops = rollback.read_journal(path)
            if not ops:
                path.unlink(missing_ok=True)
                continue
            box = QMessageBox(QMessageBox.Warning, __app_name__,
                              _("È stato trovato un batch interrotto ({n} operazioni eseguite "
                                "prima della chiusura).\n\nVuoi ripristinare lo stato "
                                "originale?").format(n=len(ops)), parent=self)
            revert = box.addButton(_("Ripristina nomi originali"), QMessageBox.AcceptRole)
            box.addButton(_("Mantieni (salva nel log per Undo)"), QMessageBox.RejectRole)
            box.exec()
            count, errors = rollback.recover_journal(path, revert=box.clickedButton() is revert)
            if errors:
                QMessageBox.warning(self, __app_name__,
                                    _("{ok} file sistemati, {n} errori:").format(
                                        ok=count, n=len(errors)) + "\n" +
                                    "\n".join(f"{p}: {e}" for p, e in errors[:15]))

    def on_about(self) -> None:
        QMessageBox.about(
            self, _("Informazioni su {app}").format(app=__app_name__),
            f"<h3>{__app_name__} {__version__}</h3><p>"
            + _("Rinomina massiva di file, veloce e sicura.") + "<br>"
            + _("Open source con licenza MIT.") + "<br>"
            + f'<a href="{__url__}">{__url__.removeprefix("https://")}</a> · {__author__}</p>'
            f"<p>Python {sys.version.split()[0]} · Qt for Python (PySide6)<br>"
            + _("Log di rollback:") + f" <code>{rollback.logs_dir()}</code></p>")


# ============================================================ job nei worker
def _compute_job(chain: RuleChain, items: list, version: int, *, report, is_cancelled):
    computed = chain.compute_full(items, cancel=is_cancelled,
                                  progress=lambda d, t: report(d, t, ""))
    return version, items, computed


def _scan_job(paths: list[str], opts: ScanOptions, known: set[str], *, report, is_cancelled):
    result = scanner.scan(paths, opts, progress=lambda n, d: report(n, 0, d),
                          cancel=is_cancelled, known_paths=known)
    scanner.sort_items(result.items)
    return result, known


def _rename_job(ops, mode, *, report, is_cancelled):
    log = rollback.RollbackLog("rename", mode=mode)
    result = None
    try:
        result = execute(ops, log, progress=lambda d, t: report(d, t), cancel=is_cancelled)
    finally:
        log.finish(result or ExecutionResult(total=len(ops)))
    return result


def _undo_job(log, *, report, is_cancelled):
    return rollback.undo(log, progress=lambda d, t: report(d, t), cancel=is_cancelled)
