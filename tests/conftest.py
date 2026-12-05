import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(autouse=True)
def italian_language():
    """I test usano i messaggi italiani salvo dove cambiano lingua esplicitamente."""
    from fileshift.core import i18n
    i18n.set_language("it")
    yield
    i18n.set_language("it")


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path_factory, monkeypatch):
    """Ogni test scrive i log di rollback in una cartella temporanea separata."""
    data = tmp_path_factory.mktemp("rf_data")
    monkeypatch.setenv("FILESHIFT_DATA_DIR", str(data))
    yield data


def make_files(folder: Path, names, content=None):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text(content or name, encoding="utf-8")
    return folder


def read_tree(folder: Path) -> dict[str, str]:
    """{nome: contenuto} per verificare che i contenuti seguano i nomi."""
    return {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir() if p.is_file()}


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
