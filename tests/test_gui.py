"""Smoke test della GUI (piattaforma Qt offscreen, nessun display richiesto)."""
import os
import time

import pytest

pytest.importorskip("PySide6")

from conftest import make_files, read_tree  # noqa: E402
from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from fileshift.core.models import Status  # noqa: E402
from fileshift.core.rules import RuleChain, make_rule  # noqa: E402


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def wait_until(app, cond, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    from fileshift.main_window import MainWindow
    from fileshift.theme import ThemeManager
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    theme = ThemeManager(app, "light")
    win = MainWindow(theme, settings)
    yield win
    win.close()


def idle(win):
    return win._compute_task is None and not win._preview_timer.isActive() \
        and win._busy_task is None


def test_theme_modes(app, window):
    for mode in ("dark", "light", "auto"):
        window.theme.set_mode(mode)
        assert window.theme.mode == mode
    window.theme.set_mode("dark")
    assert window.theme.is_dark


def test_preview_rename_and_undo(app, window, tmp_path):
    folder = make_files(tmp_path / "files", ["01.webp", "02.webp", "10.webp"])
    window.add_paths([str(folder)], wait=True)
    window.set_chain(RuleChain([make_rule("newname", template="<IncNrDir:001>")]))
    assert wait_until(app, lambda: idle(window))
    assert [i.new_name for i in window.items] == ["001.webp", "002.webp", "003.webp"]
    assert window.model.rowCount() == 3
    assert window.start_btn.isEnabled()

    window.on_start()
    assert wait_until(app, lambda: idle(window) and window.items[0].status == Status.DONE)
    assert sorted(read_tree(folder)) == ["001.webp", "002.webp", "003.webp"]

    window.on_undo_last()
    assert wait_until(app, lambda: idle(window) and window.items[0].name == "01.webp")
    assert sorted(read_tree(folder)) == ["01.webp", "02.webp", "10.webp"]


def test_filter_and_rule_error(app, window, tmp_path):
    folder = make_files(tmp_path / "f", ["a.txt", "b.txt", "c.txt"])
    window.add_paths([str(folder)], wait=True)
    window.set_chain(RuleChain([make_rule("replace", find="[a", match_mode="regex")]))
    assert wait_until(app, lambda: idle(window))
    assert window._rule_error
    assert not window.start_btn.isEnabled()
    window.set_chain(RuleChain([make_rule("replace", find="a", replace="b")]))
    assert wait_until(app, lambda: idle(window))
    assert window._rule_error == ""
    window.status_combo.setCurrentIndex(window.status_combo.findData("problems"))
    assert window.model.rowCount() == 1        # a->b collide con b esistente
    window.search_edit.setText("zzz")
    window._apply_filter()
    assert window.model.rowCount() == 0


def test_all_methods_have_working_editor(app, window):
    from fileshift.widgets import methods_in_order
    for cls in methods_in_order():
        window.add_rule(cls.TYPE)
        window.rule_editor.set_rule(window.chain.rules[window.rule_list.currentRow()])
    assert len(window.chain.rules) == 14


def test_copy_mode_and_info_column(app, window, tmp_path):
    folder = make_files(tmp_path / "src", ["a.txt"])
    window.add_paths([str(folder)], wait=True)
    window.mode_combo.setCurrentIndex(window.mode_combo.findData("copy"))
    window.dest_edit.setText(str(tmp_path / "out"))
    window.set_chain(RuleChain([make_rule("newname", template="<Name>_c")]))
    assert wait_until(app, lambda: idle(window))
    assert window.items[0].status == Status.OK
    window.info_edit.setText("<Dir>|<Size>")
    window._apply_info_column()
    from fileshift.preview_model import COL_INFO
    assert window.model.data(window.model.index(0, COL_INFO)) == "src|5"
    window.on_start()
    assert wait_until(app, lambda: idle(window) and window.items[0].status == Status.DONE)
    assert (tmp_path / "out" / "a_c.txt").exists() and (folder / "a.txt").exists()


def test_restore_last_chain_and_recent(app, tmp_path, monkeypatch):
    from fileshift.main_window import MainWindow
    from fileshift.theme import ThemeManager
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    theme = ThemeManager(app, "light")
    win = MainWindow(theme, settings)
    win.set_chain(RuleChain([make_rule("trim"), make_rule("renumber", padding=4)]))
    win.rule_list.setCurrentRow(1)
    win._autosave_chain()               # salvataggio automatico (anche senza chiusura)
    win._remember_chain()
    assert len(win._recent_chains()) == 1
    win._fill_recent_menu()
    assert any("Numerazione" in a.text() for a in win.recent_menu.actions())
    win.deleteLater()

    reopened = MainWindow(theme, settings)
    assert [r.TYPE for r in reopened.chain] == ["trim", "renumber"]
    assert reopened.chain.rules[1].padding == 4
    assert reopened.rule_list.currentRow() == 1
    reopened.act_restore_last.setChecked(False)
    reopened.deleteLater()
    fresh = MainWindow(theme, settings)
    assert len(fresh.chain) == 0
    fresh.deleteLater()


def test_english_interface(app, tmp_path):
    from fileshift.core import i18n
    from fileshift.main_window import MainWindow
    from fileshift.theme import ThemeManager
    i18n.set_language("en")
    win = MainWindow(ThemeManager(app, "light"), QSettings(str(tmp_path / "e.ini"),
                                                          QSettings.IniFormat))
    assert win.start_btn.text() == "Start renaming"
    assert win.model.headerData(0, Qt.Horizontal) == "Name"
    win.add_rule("replace")
    assert win.rule_editor._title.text() == "5. Replace"
    win.close()


def test_session_counter(app, window, tmp_path):
    folder = make_files(tmp_path / "s", ["a.txt", "b.txt"])
    window.add_paths([str(folder)], wait=True)
    assert window.session_renamed == 0
    window.set_chain(RuleChain([make_rule("insert", text="x_")]))
    assert wait_until(app, lambda: idle(window))
    window.on_start()
    assert wait_until(app, lambda: idle(window) and window.items[0].status == Status.DONE)
    assert window.session_renamed == 2
    assert "2" in window.lbl_session.text()
    window.on_undo_last()
    assert wait_until(app, lambda: idle(window) and window.session_counts["undo"] == 2)
    assert window.session_renamed == 2            # il contatore non scende con l'Undo
