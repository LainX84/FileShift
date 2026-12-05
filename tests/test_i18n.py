"""Traduzioni: catalogo inglese, file di lingua esterni e lingua attiva."""
import json
import sys
from pathlib import Path

import pytest

from fileshift.core import i18n
from fileshift.core.models import Status
from fileshift.core.rules import RuleChain, make_rule

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import i18n_extract  # noqa: E402

EN = i18n.load_catalog(i18n.BUILTIN_DIR / "FileShift-i18n-en.json").strings


@pytest.fixture(autouse=True)
def restore_language(tmp_path, monkeypatch):
    monkeypatch.setenv("FILESHIFT_LANG_DIR", str(tmp_path / "lang"))
    i18n.discover(refresh=True)
    yield
    monkeypatch.delenv("FILESHIFT_LANG_DIR")
    i18n.discover(refresh=True)
    i18n.set_language("it")


def write_catalog(folder, code, strings, **meta):
    folder.mkdir(parents=True, exist_ok=True)
    data = {"format": "fileshift-i18n", "version": 1, "language": code, "name": code.upper(),
            "strings": strings, **meta}
    path = folder / f"FileShift-i18n-{code}.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_catalog_is_complete():
    missing = [t for t in i18n_extract.all_strings() if t not in EN]
    assert missing == [], f"testi senza traduzione: {missing[:10]}"


def test_placeholders_match():
    for source, target in EN.items():
        assert i18n.placeholders(source) == i18n.placeholders(target), source


def test_switch_language():
    assert i18n.set_language("en") == "en"
    assert Status.COLLISION.label == "Collision"
    rule = make_rule("renumber", padding=3)
    assert rule.describe().startswith("Numbering 001")
    i18n.set_language("it")
    assert Status.COLLISION.label == "Collisione"
    assert rule.describe().startswith("Numerazione 001")


def test_messages_translated_in_analysis(tmp_path):
    from conftest import make_files

    from fileshift.core.renamer import analyze
    from fileshift.core.scanner import scan
    i18n.set_language("en")
    res = scan([str(make_files(tmp_path, ["a.txt", "b.txt"]))])
    analyze(res.items, ["x.txt", "x.txt"], res.dir_entries)
    assert res.items[0].message == "Duplicate in the folder"
    with pytest.raises(Exception, match="Invalid regex"):
        RuleChain([make_rule("replace", find="[", match_mode="regex")]).compute(res.items)


def test_auto_detection(monkeypatch):
    monkeypatch.setenv("FILESHIFT_LANG", "it_IT.UTF-8")
    assert i18n.resolve("auto") == "it"
    monkeypatch.setenv("FILESHIFT_LANG", "de_DE.UTF-8")
    assert i18n.resolve("auto") == "en"
    assert i18n.resolve("en") == "en" and i18n.resolve("xx") == "en"


def test_cli_lang(tmp_path, capsys):
    from fileshift.cli import main
    assert main(["methods", "--lang", "en", "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "New name with tags" in out and "Nuovo nome" not in out
    assert main(["methods", "--lang", "it", "--no-color"]) == 0
    assert "Nuovo nome con tag" in capsys.readouterr().out


def test_thousands_separator():
    i18n.set_language("it")
    assert i18n.thousands(50000) == "50.000"
    i18n.set_language("en")
    assert i18n.thousands(50000) == "50,000"


def test_external_language_file(tmp_path):
    write_catalog(tmp_path / "lang", "fr", {"Collisione": "Collision (fr)", "Rinomina": "Renommer",
                                            "{n} file": "{x} fichiers"},
                  name="Français", authors=["Anna"], thousands_separator=" ")
    i18n.discover(refresh=True)
    assert i18n.languages()["fr"] == "Français"
    assert i18n.set_language("fr") == "fr"
    assert Status.COLLISION.label == "Collision (fr)"
    assert i18n._("Rinomina") == "Renommer"
    assert i18n._("{n} file") == EN.get("{n} file", "{n} file")   # segnaposto sbagliato: scartato
    assert i18n._("Nuovo nome") == "New name"            # mancante -> inglese
    assert i18n.thousands(50000) == "50 000"
    assert 0 < i18n.coverage("fr") < 0.1
    assert i18n.current_catalog().problems


def test_auto_picks_external_language(tmp_path, monkeypatch):
    write_catalog(tmp_path / "lang", "pt_BR", {"Rinomina": "Renomear"})
    i18n.discover(refresh=True)
    monkeypatch.setenv("FILESHIFT_LANG", "pt_BR.UTF-8")
    assert i18n.resolve("auto") == "pt_br"
    monkeypatch.setenv("FILESHIFT_LANG", "pt_PT.UTF-8")
    assert i18n.resolve("auto") == "pt_br"               # stessa lingua, altra regione
    assert i18n.resolve("pt-BR") == "pt_br"
    assert i18n.discover()["pt_br"].qt_name == "pt_BR"


def test_invalid_files_are_reported(tmp_path):
    folder = tmp_path / "lang"
    folder.mkdir()
    (folder / "FileShift-i18n-de.json").write_text("{rotto", encoding="utf-8")
    write_catalog(folder, "it", {"Rinomina": "x"})
    write_catalog(folder, "es", {"Rinomina": "Renombrar"}, format="altro")
    i18n.discover(refresh=True)
    assert set(i18n.languages()) == {"auto", "it", "en"}
    assert len(i18n.discovery_errors()) == 3


def test_external_english_is_merged(tmp_path):
    write_catalog(tmp_path / "lang", "en", {"Rinomina": "Rename!"})
    i18n.discover(refresh=True)
    i18n.set_language("en")
    assert i18n._("Rinomina") == "Rename!"
    assert i18n._("Nuovo nome") == "New name"            # il resto resta quello incluso


def test_template_and_check(tmp_path, capsys):
    from fileshift.cli import main
    out_dir = tmp_path / "lang"
    assert main(["languages", "--new", "de", "-o", str(out_dir)]) == 0
    path = out_dir / "FileShift-i18n-de.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["strings"] == EN and data["language"] == "de"
    assert main(["languages", "--new", "de", "-o", str(out_dir)]) == 2   # esiste già
    data["strings"] = {"Collisione": "Kollision", "Vecchio testo": "Alt"}
    path.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert main(["languages", "--check", str(path), "--no-color", "--lang", "it"]) == 0
    out = capsys.readouterr().out
    assert "Vecchio testo" in out and "Testi mancanti" in out and "Collisione" not in out.split("non più")[1]
    i18n.discover(refresh=True)
    assert main(["languages", "--no-color"]) == 0
    assert "de" in i18n.languages()
    assert main(["methods", "--lang", "de", "--no-color"]) == 0      # --lang accetta le nuove lingue
