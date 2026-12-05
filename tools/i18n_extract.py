#!/usr/bin/env python3
"""Elenca i testi da tradurre e controlla il catalogo inglese.

Uso:
    python tools/i18n_extract.py            # testi mancanti in FileShift-i18n-en.json
    python tools/i18n_extract.py --all      # elenca tutti i testi traducibili
    python tools/i18n_extract.py --prune    # toglie dal catalogo inglese i testi non più usati

Il catalogo inglese è ``src/fileshift/lang/FileShift-i18n-en.json`` ed è il
modello per le altre lingue (vedi ``lang/README.md``).

Raccoglie le stringhe passate a ``_()`` / ``N_()`` nel codice e i testi
dichiarativi dei metodi (etichette, descrizioni, campi, scelte, tag).
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "fileshift"
sys.path.insert(0, str(ROOT / "src"))


def source_strings() -> dict[str, str]:
    found: dict[str, str] = {}
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("_", "N_") and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value, f"{path.relative_to(ROOT)}:{node.lineno}")
    return found


def declarative_strings() -> dict[str, str]:
    from fileshift.core.rules import METHODS
    found: dict[str, str] = {}
    for cls in METHODS.values():
        where = f"method {cls.TYPE}"
        for text in (cls.LABEL, cls.SHORT, cls.DESCRIPTION):
            if text:
                found.setdefault(text, where)
        for spec in cls.FIELDS:
            for text in (spec.label, spec.tooltip, *(c[1] for c in spec.choices)):
                if text:
                    found.setdefault(text, f"{where}.{spec.key}")
    return found


def all_strings() -> dict[str, str]:
    return {**declarative_strings(), **source_strings()}


def english_path() -> Path:
    from fileshift.core.i18n import BUILTIN_DIR, FILE_PREFIX
    return BUILTIN_DIR / f"{FILE_PREFIX}en.json"


def main() -> int:
    import json

    from fileshift.core.i18n import load_catalog
    catalog = load_catalog(english_path())
    EN = catalog.strings  # noqa: N806
    for problem in catalog.problems:
        print(problem, file=sys.stderr)
    strings = all_strings()
    if "--all" in sys.argv:
        for text, where in strings.items():
            print(f"{where}\t{text!r}")
        return 0
    missing = {t: w for t, w in strings.items() if t not in EN}
    for text, where in missing.items():
        print(f"{where}\t{text!r}")
    unused = [t for t in EN if t not in strings]
    if "--prune" in sys.argv and unused:
        data = json.loads(english_path().read_text(encoding="utf-8"))
        data["strings"] = {k: v for k, v in data["strings"].items() if k in strings}
        english_path().write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")
        print(f"rimossi {len(unused)} testi inutilizzati", file=sys.stderr)
        unused = []
    print(f"\n{len(strings)} testi, {len(missing)} mancanti, {len(unused)} inutilizzati nel catalogo",
          file=sys.stderr)
    return 1 if missing or catalog.problems else 0


if __name__ == "__main__":
    sys.exit(main())
