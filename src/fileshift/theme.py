"""Temi Chiaro / Scuro / Automatico (segue il tema del sistema operativo).

Usa lo stile Fusion con palette personalizzate, identico su Windows, Linux e
macOS. In modalità automatica legge ``QStyleHints.colorScheme()`` (Qt ≥ 6.5)
e reagisce al cambio di tema del sistema in tempo reale; per versioni Qt più
vecchie usa un rilevamento specifico per piattaforma.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QApplication

from .core.i18n import N_
from .core.models import Status

MODES = ("auto", "light", "dark")
MODE_LABELS = {"auto": N_("Automatico (sistema)"), "light": N_("Chiaro"), "dark": N_("Scuro")}

ACCENT_LIGHT = "#2563eb"
ACCENT_DARK = "#4c8dff"

LIGHT = {
    "window": "#f3f4f6", "window_text": "#1f2328", "base": "#ffffff", "alt_base": "#f6f8fa",
    "text": "#1f2328", "button": "#f6f7f9", "button_text": "#1f2328", "mid": "#d0d7de",
    "dark": "#9aa4ae", "light": "#ffffff", "highlight": ACCENT_LIGHT, "highlight_text": "#ffffff",
    "tooltip_base": "#ffffff", "tooltip_text": "#1f2328", "link": ACCENT_LIGHT,
    "placeholder": "#8c959f", "disabled": "#a0a7b0", "header": "#e4e7eb", "border": "#d0d7de",
    "panel_header_text": "#3b4148",
}
DARK = {
    "window": "#1e1f22", "window_text": "#e6e6e9", "base": "#26282c", "alt_base": "#2b2d32",
    "text": "#e6e6e9", "button": "#2b2d31", "button_text": "#e6e6e9", "mid": "#3a3d42",
    "dark": "#0f1012", "light": "#4a4e55", "highlight": ACCENT_DARK, "highlight_text": "#ffffff",
    "tooltip_base": "#2b2d31", "tooltip_text": "#e6e6e9", "link": "#7aa7ff",
    "placeholder": "#868c95", "disabled": "#6b7078", "header": "#2f3236", "border": "#3d4046",
    "panel_header_text": "#c9ccd1",
}

# (testo, sfondo) per lo stato nella tabella di anteprima
STATUS_COLORS = {
    False: {
        Status.OK: ("#1a7f37", None),
        Status.UNCHANGED: ("#6e7781", None),
        Status.COLLISION: ("#bc4c00", "#fff1e5"),
        Status.INVALID: ("#cf222e", "#ffebe9"),
        Status.ERROR: ("#cf222e", "#ffebe9"),
        Status.DONE: ("#0969da", "#ddf4ff"),
        Status.FAILED: ("#cf222e", "#ffebe9"),
    },
    True: {
        Status.OK: ("#57d38c", None),
        Status.UNCHANGED: ("#8b929b", None),
        Status.COLLISION: ("#ffa657", "#3a2717"),
        Status.INVALID: ("#ff7b72", "#3d1d1f"),
        Status.ERROR: ("#ff7b72", "#3d1d1f"),
        Status.DONE: ("#79c0ff", "#14283f"),
        Status.FAILED: ("#ff7b72", "#3d1d1f"),
    },
}


def _system_dark_fallback() -> bool:
    try:
        if sys.platform.startswith("win"):
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
        if sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                                 capture_output=True, text=True, timeout=2)
            return "dark" in out.stdout.lower()
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                             capture_output=True, text=True, timeout=2)
        if "dark" in out.stdout.lower():
            return True
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
                             capture_output=True, text=True, timeout=2)
        return "dark" in out.stdout.lower()
    except Exception:
        return False


def system_is_dark() -> bool:
    app = QGuiApplication.instance()
    hints = app.styleHints() if app else None
    scheme = getattr(hints, "colorScheme", None)
    if scheme is not None:
        value = scheme()
        if value == Qt.ColorScheme.Dark:
            return True
        if value == Qt.ColorScheme.Light:
            return False
    return _system_dark_fallback()


def build_palette(c: dict) -> QPalette:
    p = QPalette()
    roles = {
        QPalette.Window: "window", QPalette.WindowText: "window_text", QPalette.Base: "base",
        QPalette.AlternateBase: "alt_base", QPalette.Text: "text", QPalette.Button: "button",
        QPalette.ButtonText: "button_text", QPalette.Mid: "mid", QPalette.Dark: "dark",
        QPalette.Light: "light", QPalette.Midlight: "mid", QPalette.Shadow: "dark",
        QPalette.Highlight: "highlight", QPalette.HighlightedText: "highlight_text",
        QPalette.ToolTipBase: "tooltip_base", QPalette.ToolTipText: "tooltip_text",
        QPalette.Link: "link", QPalette.PlaceholderText: "placeholder",
        QPalette.BrightText: "highlight_text",
    }
    for role, key in roles.items():
        p.setColor(role, QColor(c[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    p.setColor(QPalette.Disabled, QPalette.Highlight, QColor(c["mid"]))
    return p


def _check_image() -> str:
    """Disegna il segno di spunta per le checkbox (1x e @2x) e ne restituisce il percorso."""
    folder = Path(tempfile.gettempdir()) / "fileshift-theme"
    folder.mkdir(exist_ok=True)
    for scale, name in ((1, "check.png"), (2, "check@2x.png")):
        size = 14 * scale
        img = QImage(size, size, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("white"), 2.0 * scale)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        path = QPainterPath()
        path.moveTo(3.2 * scale, 7.4 * scale)
        path.lineTo(5.9 * scale, 10.0 * scale)
        path.lineTo(10.8 * scale, 4.2 * scale)
        p.drawPath(path)
        p.end()
        img.save(str(folder / name))
    return (folder / "check.png").as_posix()


def build_stylesheet(c: dict, dark: bool) -> str:
    accent = ACCENT_DARK if dark else ACCENT_LIGHT
    accent_hover = "#6a9fff" if dark else "#1d4ed8"
    indicator_border = "#7d838c" if dark else "#8c959f"
    check = _check_image()
    return f"""
QCheckBox::indicator, QAbstractItemView::indicator {{
    width: 14px; height: 14px; border: 1px solid {indicator_border};
    border-radius: 3px; background: {c['base']};
}}
QCheckBox::indicator:hover, QAbstractItemView::indicator:hover {{ border-color: {accent}; }}
QCheckBox::indicator:checked, QAbstractItemView::indicator:checked {{
    background: {accent}; border-color: {accent}; image: url("{check}");
}}
QCheckBox::indicator:disabled {{ background: {c['window']}; border-color: {c['mid']}; }}
QLabel#PanelHeader {{
    background: {c['header']}; color: {c['panel_header_text']};
    font-weight: 600; font-size: 13px; padding: 6px 10px; border-radius: 4px;
}}
QPushButton#PrimaryButton {{
    background: {accent}; color: white; border: none; border-radius: 6px;
    font-weight: 700; font-size: 14px; padding: 8px 22px;
}}
QPushButton#PrimaryButton:hover {{ background: {accent_hover}; }}
QPushButton#PrimaryButton:disabled {{ background: {c['mid']}; color: {c['disabled']}; }}
QPushButton#MethodButton {{
    text-align: left; padding: 5px 8px; border: 1px solid {c['border']};
    border-radius: 4px; background: {c['base']};
}}
QPushButton#MethodButton:hover {{ border-color: {accent}; color: {accent}; }}
QToolBar {{ spacing: 4px; border: none; padding: 4px; }}
QToolBar QToolButton {{ padding: 4px 6px; border-radius: 4px; }}
QToolBar QToolButton:hover {{ background: {c['header']}; }}
QTableView {{ gridline-color: {c['border']}; border: 1px solid {c['border']}; }}
QHeaderView::section {{
    background: {c['header']}; color: {c['text']}; padding: 4px 6px; border: none;
    border-right: 1px solid {c['border']}; border-bottom: 1px solid {c['border']};
}}
QListWidget, QTreeWidget, QScrollArea#EditorScroll {{ border: 1px solid {c['border']}; border-radius: 4px; }}
QStatusBar {{ border-top: 1px solid {c['border']}; }}
QStatusBar QLabel {{ padding: 0 6px; }}
QSplitter::handle {{ background: {c['window']}; }}
"""


class ThemeManager(QObject):
    """Applica il tema e segue i cambi del sistema in modalità automatica."""

    themeChanged = Signal(bool)     # True se scuro

    def __init__(self, app: QApplication, mode: str = "auto") -> None:
        super().__init__(app)
        self.app = app
        self._mode = mode if mode in MODES else "auto"
        self._dark = False
        self._applying = False
        app.setStyle("Fusion")
        hints = app.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(self._on_system_change)
        self.apply()

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def is_dark(self) -> bool:
        return self._dark

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            mode = "auto"
        self._mode = mode
        self.apply()

    def _on_system_change(self, *_args) -> None:
        if self._mode == "auto" and not self._applying:
            self.apply()

    def apply(self) -> None:
        self._applying = True
        try:
            hints = self.app.styleHints()
            # Qt ≥ 6.8: allinea anche la barra del titolo nativa (Windows/macOS)
            if self._mode == "auto":
                if hasattr(hints, "unsetColorScheme"):
                    hints.unsetColorScheme()
                dark = system_is_dark()
            else:
                dark = self._mode == "dark"
                if hasattr(hints, "setColorScheme"):
                    hints.setColorScheme(Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light)
            colors = DARK if dark else LIGHT
            self.app.setPalette(build_palette(colors))
            self.app.setStyleSheet(build_stylesheet(colors, dark))
            self._dark = dark
        finally:
            self._applying = False
        self.themeChanged.emit(dark)
