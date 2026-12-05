"""Bootstrap dell'applicazione Qt."""
from __future__ import annotations

import sys
from pathlib import Path

from . import __app_name__, __version__


def asset_path(relative: str) -> Path | None:
    """Trova un asset sia da sorgenti sia nelle build PyInstaller/Nuitka."""
    here = Path(__file__).resolve()
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass))
    candidates += [here.parents[2], here.parents[1], Path(sys.executable).resolve().parent,
                   Path(sys.argv[0]).resolve().parent]
    for base in candidates:
        p = base / relative
        if p.exists():
            return p
    return None


def _windows_app_id() -> None:
    """Fa usare a Windows l'icona dell'app nella barra delle applicazioni."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                f"FileShift.FileShift.{__version__}")
        except Exception:
            pass


def install_language(app, code: str | None) -> str:
    """Attiva la lingua per FileShift e per i testi standard di Qt (Sì/No, dialoghi)."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    from .core.i18n import current_catalog, set_language
    lang = set_language(code)
    locale = QLocale(current_catalog().qt_name)
    translator = QTranslator(app)
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    if translator.load(locale, "qtbase", "_", path):
        app.installTranslator(translator)
    QLocale.setDefault(locale)
    return lang


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from .main_window import MainWindow
    from .theme import ThemeManager

    _windows_app_id()
    argv = list(sys.argv if argv is None else argv)
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__app_name__)
    app.setApplicationVersion(__version__)
    icon = asset_path("assets/icon.png")
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))

    settings = QSettings(__app_name__, __app_name__)
    from .core import rollback
    if rollback.is_portable():  # impostazioni accanto all'eseguibile
        ini = rollback.data_dir() / "settings.ini"
        settings = QSettings(str(ini), QSettings.IniFormat)
    install_language(app, settings.value("ui/language", "auto", str))

    theme = ThemeManager(app, settings.value("ui/theme", "auto", str))
    window = MainWindow(theme, settings)
    window.show()
    paths = [a for a in argv[1:] if Path(a).exists()]
    if paths:   # "Apri con..." / trascinamento sull'eseguibile
        window.add_paths(paths)
    return app.exec()
