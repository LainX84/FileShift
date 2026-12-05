#!/usr/bin/env python3
"""Genera automaticamente gli screenshot della GUI per il README.

Crea una cartella temporanea con file di esempio realistici, apre la finestra
principale (anche senza display, con la piattaforma Qt "offscreen"), applica
una catena di regole e salva:

  assets/screenshots/main-window.png     tema chiaro: tag EXIF, date dei file, colonna Info
  assets/screenshots/rules-preview.png   tema scuro: regex con gruppi + collisioni
  assets/screenshots/script-copy.png     tema scuro: metodo Script (Python) in modalità Copia
  assets/screenshots/en/*.png            le stesse schermate con l'interfaccia in inglese

Uso:  python assets/generate_screenshots.py            # italiano + inglese
      python assets/generate_screenshots.py --lang en  # solo una lingua
      (su Linux senza desktop: QT_QPA_PLATFORM=offscreen python assets/generate_screenshots.py)
Non tocca le impostazioni né i log reali dell'utente.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "assets" / "screenshots"

_tmp = tempfile.mkdtemp(prefix="fileshift-shots-")
os.environ["FILESHIFT_DATA_DIR"] = os.path.join(_tmp, "data")   # log isolati

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from fileshift.core import i18n  # noqa: E402
from fileshift.core.methods.script import PY_EXAMPLE  # noqa: E402
from fileshift.core.rules import RuleChain, make_rule  # noqa: E402
from fileshift.main_window import MainWindow  # noqa: E402
from fileshift.theme import ThemeManager  # noqa: E402


def make_sample_tree(base: Path) -> Path:
    root = base / "Foto"
    days = {
        "2024 - Vacanze Sardegna/Giorno 1": 14,
        "2024 - Vacanze Sardegna/Giorno 2": 11,
        "2024 - Matrimonio Giulia e Marco": 9,
    }
    mtime = time.mktime((2024, 7, 12, 9, 35, 0, 0, 0, -1))
    n = 0
    for folder, count in days.items():
        d = root / folder
        d.mkdir(parents=True, exist_ok=True)
        for i in range(count):
            n += 1
            if i % 4 == 0:
                name = f"IMG_20240712_{93512 + i * 37:06d}.JPG"
            elif i % 4 == 1:
                name = f"DSC_{40 + i:04d}.jpg"
            elif i % 4 == 2:
                name = f"foto mare ({i}).jpeg"
            else:
                name = f"WhatsApp Image 2024-07-1{i % 9} at 18.{i:02d}.{i * 3 % 60:02d}.jpeg"
            p = d / name
            shot = mtime + n * 613 - 86400 * 3
            if not _write_jpeg(p, shot, ("Pixel 8", "Canon EOS R6", "iPhone 15")[i % 3], i):
                p.write_bytes(b"\xff\xd8\xff" + os.urandom(2000 + 997 * i))
            os.utime(p, (mtime + n * 613, mtime + n * 613))
    return root


def _write_jpeg(path: Path, shot: float, model: str, i: int) -> bool:
    """JPEG reale con EXIF (data di scatto, modello) se Pillow è installato."""
    try:
        from PIL import Image
    except ImportError:
        return False
    img = Image.new("RGB", (64 + i, 48), (40 + i * 9 % 200, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = model.split()[0]
    exif[0x0110] = model
    exif.get_ifd(0x8769)[0x9003] = time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(shot))
    img.save(path, "JPEG", exif=exif, quality=60)
    return True


def make_conflict_tree(base: Path) -> Path:
    root = base / "Musica"
    d = root / "Album misti"
    d.mkdir(parents=True, exist_ok=True)
    names = ["01 - Intro.mp3", "02 - Lungo il fiume.mp3", "02 - Lungo il fiume (live).mp3",
             "03 - Notte d'estate.mp3", "04 - Finale.mp3", "Track 05 - Bonus.mp3",
             "track_06_demo.MP3", "07 - Riprise.flac", "08 - Notte d'estate.mp3",
             "09 - Epilogo.ogg", "10 - Ciao.mp3", "copertina.png"]
    for i, name in enumerate(names):
        (d / name).write_bytes(os.urandom(3000 + i * 1500))
    (d / "Notte d'estate.mp3").write_bytes(b"gia esistente")   # collisione con file su disco
    return root


def pick_font(app: QApplication) -> None:
    families = set(QFontDatabase.families())
    for fam in ("Segoe UI", "Inter", "Open Sans", "Noto Sans", "DejaVu Sans"):
        if fam in families:
            app.setFont(QFont(fam, 10))
            return


def settle(app: QApplication, win: MainWindow, timeout: float = 20.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if win._compute_task is None and not win._preview_timer.isActive() \
                and win._busy_task is None:
            for _ in range(5):
                app.processEvents()
                time.sleep(0.02)
            return
        time.sleep(0.02)


def shoot(win: MainWindow, name: str) -> None:
    out = OUT if i18n.get_language() == "it" else OUT / i18n.get_language()
    out.mkdir(parents=True, exist_ok=True)
    path = out / name
    win.grab().save(str(path))
    print(f"  {path.relative_to(ROOT)}")


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    pick_font(app)
    icon = ROOT / "assets" / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    langs = [sys.argv[sys.argv.index("--lang") + 1]] if "--lang" in sys.argv else ["it", "en"]
    for n, lang in enumerate(langs):
        i18n.set_language(lang)
        shots(app, Path(_tmp) / f"{lang}{n}")


def shots(app: QApplication, base: Path) -> None:
    base.mkdir(parents=True, exist_ok=True)
    settings = QSettings(str(base / "settings.ini"), QSettings.IniFormat)
    theme = ThemeManager(app, "light")

    # --- 1) finestra principale, tema chiaro --------------------------------
    win = MainWindow(theme, settings)
    win.resize(1500, 900)
    win.show()
    win.add_paths([str(make_sample_tree(base))], wait=True)
    win.info_edit.setText("<EXIF:Model>")
    win.set_chain(RuleChain([
        make_rule("newname", template="<EXIF:DateTimeOriginal:%Y-%m-%d_%H%M%S> <Dir>"),
        make_rule("replace", find="Giorno ", replace="G"),
        make_rule("renumber", placement="suffix", padding=3, separator=" #", reset="folder"),
        make_rule("case", mode="lower", apply_to="ext"),
        make_rule("timestamp", source="exif", set_created=True),
    ]))
    win._apply_info_column()
    win.rule_list.setCurrentRow(0)
    settle(app, win)
    win.table.clearSelection()
    win.table.selectRow(3)
    settle(app, win)
    shoot(win, "main-window.png")
    win.close()

    # --- 2) regex con gruppi + collisioni, tema scuro -----------------------
    theme.set_mode("dark")
    win2 = MainWindow(theme, settings)
    win2.resize(1500, 900)
    win2.show()
    win2.on_clear()
    win2.info_edit.setText("")
    win2._apply_info_column()
    win2.add_paths([str(make_conflict_tree(base))], wait=True)
    win2.set_chain(RuleChain([
        make_rule("replace", find=r"^(?:track[ _]*)?(\d+)[ _-]+(?:- )?", replace="",
                  match_mode="regex"),
        make_rule("replace", find=r"\s*\((live|demo)\)", replace=" [$1]", match_mode="regex"),
        make_rule("case", mode="title"),
        make_rule("case", mode="lower", apply_to="ext"),
    ]))
    win2.rule_list.setCurrentRow(1)
    settle(app, win2)
    shoot(win2, "rules-preview.png")

    # --- 3) script Python + modalità Copia, tema scuro ----------------------
    win2.mode_combo.setCurrentIndex(win2.mode_combo.findData("copy"))
    win2.dest_edit.setText(str(base / "Musica pulita"))
    win2.keep_structure_chk.setChecked(True)
    win2.set_chain(RuleChain([
        make_rule("swap", separator=" - "),
        make_rule("script", code=PY_EXAMPLE),
    ]))
    win2.rule_list.setCurrentRow(1)
    settle(app, win2)
    shoot(win2, "script-copy.png")
    win2.close()


if __name__ == "__main__":
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") \
            and not os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    main()
