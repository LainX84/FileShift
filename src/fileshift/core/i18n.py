"""Traduzioni dell'interfaccia.

I testi sorgente sono in italiano. ``_("testo")`` restituisce la traduzione
nella lingua attiva; ``N_("testo")`` marca un testo da tradurre più tardi
(es. etichette di classe valutate all'import) senza tradurlo subito.
I testi con valori variabili usano segnaposto: ``_("{n} file").format(n=3)``.

Le traduzioni sono file JSON ``FileShift-i18n-<codice>.json`` (formato
``fileshift-i18n``): chiavi = testo italiano, valori = traduzione. L'inglese
è incluso nel programma (``fileshift/lang``) e fa da modello e da ripiego per
i testi che mancano in un'altra lingua. Altre lingue si aggiungono mettendo
il file in una di queste cartelle (le successive hanno la precedenza):

1. ``fileshift/lang`` (incluse nel programma);
2. ``lang/`` accanto all'eseguibile (o alla radice del progetto dai sorgenti);
3. ``lang/`` nella cartella dati dell'utente (solo versione installata);
4. la cartella indicata dalla variabile ``FILESHIFT_LANG_DIR``.

Se lo stesso codice compare in più cartelle i testi vengono uniti.
"""
from __future__ import annotations

import json
import locale
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SOURCE_LANG = "it"
FALLBACK_LANG = "en"
CATALOG_FORMAT = "fileshift-i18n"
CATALOG_VERSION = 1
FILE_PREFIX = "FileShift-i18n-"
BUILTIN_DIR = Path(__file__).resolve().parent.parent / "lang"

_CODE_RE = re.compile(r"^[a-z]{2,3}(?:_[a-z0-9]{2,8})?$")
PLACEHOLDER = re.compile(r"(?<!\$)\{(\w*)\}")      # ${gruppo} delle regex non è un segnaposto


def N_(text: str) -> str:  # noqa: N802 - convenzione gettext
    """Marca un testo per la traduzione senza tradurlo."""
    return text


N_("Automatica (sistema)")


class CatalogError(ValueError):
    """File di traduzione non valido."""


@dataclass(slots=True)
class Catalog:
    code: str                      # normalizzato: "fr", "pt_br"
    name: str                      # nome nella lingua stessa: "Français"
    english_name: str = ""
    strings: dict[str, str] = field(default_factory=dict)
    authors: list[str] = field(default_factory=list)
    thousands_separator: str = ","
    paths: list[Path] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def builtin(self) -> bool:
        return self.code in (SOURCE_LANG, FALLBACK_LANG)

    @property
    def qt_name(self) -> str:
        """Codice per QLocale/QTranslator: "pt_br" -> "pt_BR"."""
        lang, _sep, region = self.code.partition("_")
        return f"{lang}_{region.upper()}" if region else lang


def normalize_code(code: str | None) -> str:
    code = (code or "").strip().replace("-", "_").split(".")[0].split("@")[0].lower()
    return code


def placeholders(text: str) -> list[str]:
    return sorted(PLACEHOLDER.findall(text))


def load_catalog(path: str | Path) -> Catalog:
    """Legge un file di traduzione; i testi con segnaposto diversi vengono scartati."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CatalogError(f"{path.name}: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != CATALOG_FORMAT:
        raise CatalogError(f'{path.name}: "format" must be "{CATALOG_FORMAT}"')
    stem = path.stem[len(FILE_PREFIX):] if path.stem.startswith(FILE_PREFIX) else ""
    code = normalize_code(data.get("language") or stem)
    if not _CODE_RE.match(code):
        raise CatalogError(f'{path.name}: invalid "language" code {code!r} (e.g. "fr", "pt_BR")')
    raw = data.get("strings")
    if not isinstance(raw, dict):
        raise CatalogError(f'{path.name}: "strings" must be an object')
    cat = Catalog(code=code, name=str(data.get("name") or code),
                  english_name=str(data.get("english_name") or ""),
                  authors=[str(a) for a in data.get("authors") or []],
                  thousands_separator=str(data.get("thousands_separator", ",")),
                  paths=[path])
    for source, target in raw.items():
        if not isinstance(target, str) or not target:
            continue
        if placeholders(source) != placeholders(target):
            cat.problems.append(f"placeholder mismatch: {source!r}")
            continue
        cat.strings[source] = target
    return cat


def _system_dirs() -> list[Path]:
    from .paths import app_base_dir, data_dir, is_portable
    dirs = [app_base_dir() / "lang"]
    if not is_portable():                   # in portable tutto resta in lang/ accanto all'eseguibile
        try:
            dirs.append(data_dir() / "lang")
        except OSError:
            pass
    extra = os.environ.get("FILESHIFT_LANG_DIR")
    if extra:
        dirs.append(Path(extra))
    return dirs


def lang_dirs() -> list[Path]:
    """Cartelle in cui cercare le traduzioni, in ordine di precedenza crescente."""
    seen: list[Path] = []
    for d in [BUILTIN_DIR, *_system_dirs()]:
        try:
            d = d.resolve()
        except OSError:
            continue
        if d not in seen:
            seen.append(d)
    return seen


def user_lang_dir() -> Path:
    """Dove l'utente può aggiungere traduzioni (scrivibile anche nella versione installata)."""
    from .paths import app_base_dir, data_dir, is_portable
    return (app_base_dir() if is_portable() else data_dir()) / "lang"


_available: dict[str, Catalog] | None = None
_errors: list[str] = []


def discover(refresh: bool = False) -> dict[str, Catalog]:
    """Lingue disponibili: italiano (sorgente), inglese e i file trovati nelle cartelle."""
    global _available
    if _available is not None and not refresh:
        return _available
    _errors.clear()
    found: dict[str, Catalog] = {
        SOURCE_LANG: Catalog(SOURCE_LANG, "Italiano", "Italian", thousands_separator="."),
    }
    for folder in lang_dirs():
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob(f"{FILE_PREFIX}*.json")):
            try:
                cat = load_catalog(path)
            except CatalogError as exc:
                _errors.append(str(exc))
                continue
            if cat.code == SOURCE_LANG:
                _errors.append(f"{path.name}: Italian is the source language")
                continue
            old = found.get(cat.code)
            if old is None:
                found[cat.code] = cat
            else:                               # unione: il file successivo vince
                old.strings.update(cat.strings)
                old.paths.extend(cat.paths)
                old.problems.extend(cat.problems)
                old.name, old.english_name = cat.name, cat.english_name or old.english_name
                old.authors = cat.authors or old.authors
                old.thousands_separator = cat.thousands_separator
    if FALLBACK_LANG not in found:              # installazione danneggiata: meglio non morire
        found[FALLBACK_LANG] = Catalog(FALLBACK_LANG, "English", "English")
        _errors.append(f"{FILE_PREFIX}{FALLBACK_LANG}.json not found")
    _available = found
    return found


def discovery_errors() -> list[str]:
    discover()
    return list(_errors)


def languages() -> dict[str, str]:
    """{codice: nome} per menu e CLI; "auto" per primo."""
    cats = discover()
    ordered = [SOURCE_LANG, FALLBACK_LANG] + sorted(c for c in cats if c not in (SOURCE_LANG, FALLBACK_LANG))
    return {"auto": "Automatica (sistema)", **{c: cats[c].name for c in ordered}}


def _is_translated(source: str, english: str, value: str | None) -> bool:
    """Un testo copiato tale e quale dall'inglese non conta come tradotto, salvo che
    l'inglese coincida con l'originale (es. "OK", "Title Case")."""
    return bool(value) and (value != english or english == source)


def coverage(code: str) -> float:
    """Frazione dei testi tradotti nella lingua (1.0 = completa)."""
    cats = discover()
    if code in (SOURCE_LANG, FALLBACK_LANG):
        return 1.0
    reference = cats[FALLBACK_LANG].strings
    if not reference:
        return 0.0
    strings = cats[code].strings
    done = sum(1 for k, en in reference.items() if _is_translated(k, en, strings.get(k)))
    return done / len(reference)


# ---------------------------------------------------------------- lingua attiva
_current = SOURCE_LANG
_catalog: dict[str, str] = {}
_fallback: dict[str, str] = {}
_thousands = "."


def _(text: str) -> str:
    if _current == SOURCE_LANG or not text:
        return text
    return _catalog.get(text) or _fallback.get(text) or text


def get_language() -> str:
    return _current


def _system_codes() -> list[str]:
    candidates: list[str] = []
    for var in ("FILESHIFT_LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        value = os.environ.get(var)
        if value:
            candidates.extend(value.split(":"))
    if sys.platform.startswith("win"):
        try:
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            candidates.append(locale.windows_locale.get(lang_id, ""))
        except Exception:
            pass
    try:
        candidates.append(locale.getlocale()[0] or "")
    except ValueError:
        pass
    return [c for c in (normalize_code(v) for v in candidates) if c and c not in ("c", "posix")]


def _match(code: str, available: dict[str, Catalog]) -> str | None:
    if code.startswith("italian"):
        code = "it"
    if code in available:
        return code
    base = code.split("_")[0]
    if base in available:
        return base
    same = sorted(c for c in available if c.split("_")[0] == base)
    return same[0] if same else None


def detect_system_language() -> str:
    """Prima lingua del sistema per cui esiste una traduzione, altrimenti inglese."""
    available = discover()
    for code in _system_codes():
        match = _match(code, available)
        if match:
            return match
    return FALLBACK_LANG


def resolve(code: str | None) -> str:
    code = normalize_code(code) or "auto"
    if code == "auto":
        return detect_system_language()
    return _match(code, discover()) or FALLBACK_LANG


def set_language(code: str | None) -> str:
    """Imposta la lingua attiva ("auto", "it", "en", "fr", ...); restituisce quella effettiva."""
    global _current, _catalog, _fallback, _thousands
    lang = resolve(code)
    cats = discover()
    _current = lang
    _catalog = cats[lang].strings
    _fallback = cats[FALLBACK_LANG].strings
    _thousands = cats[lang].thousands_separator
    return lang


def current_catalog() -> Catalog:
    return discover()[_current]


def thousands(n: int) -> str:
    """Separatore delle migliaia secondo la lingua (50.000 / 50,000 / 50 000)."""
    return f"{n:,}".replace(",", _thousands)


# ------------------------------------------------------------ strumenti traduttori
NATIVE_NAMES: dict[str, tuple[str, str]] = {
    "fr": ("Français", "French"), "de": ("Deutsch", "German"), "es": ("Español", "Spanish"),
    "pt": ("Português", "Portuguese"), "pt_br": ("Português (Brasil)", "Portuguese (Brazil)"),
    "nl": ("Nederlands", "Dutch"), "pl": ("Polski", "Polish"), "cs": ("Čeština", "Czech"),
    "sv": ("Svenska", "Swedish"), "da": ("Dansk", "Danish"), "fi": ("Suomi", "Finnish"),
    "nb": ("Norsk bokmål", "Norwegian Bokmål"), "ro": ("Română", "Romanian"),
    "hu": ("Magyar", "Hungarian"), "el": ("Ελληνικά", "Greek"), "tr": ("Türkçe", "Turkish"),
    "ru": ("Русский", "Russian"), "uk": ("Українська", "Ukrainian"), "ja": ("日本語", "Japanese"),
    "ko": ("한국어", "Korean"), "zh_cn": ("简体中文", "Chinese (Simplified)"),
    "zh_tw": ("繁體中文", "Chinese (Traditional)"), "ar": ("العربية", "Arabic"), "he": ("עברית", "Hebrew"),
}


def template_data(code: str, name: str = "", english_name: str = "") -> dict:
    """Nuovo file di traduzione: testi inglesi come punto di partenza."""
    from .. import __version__
    code = normalize_code(code)
    if not _CODE_RE.match(code) or code == SOURCE_LANG:
        raise CatalogError(f"invalid language code {code!r} (e.g. fr, de, pt_BR)")
    english = discover()[FALLBACK_LANG]
    path = BUILTIN_DIR / f"{FILE_PREFIX}{FALLBACK_LANG}.json"
    try:
        notes = json.loads(path.read_text(encoding="utf-8")).get("notes", "")
    except (OSError, ValueError):
        notes = ""
    lang, _sep, region = code.partition("_")
    return {
        "format": CATALOG_FORMAT, "version": CATALOG_VERSION,
        "language": f"{lang}_{region.upper()}" if region else lang,
        "name": name or NATIVE_NAMES.get(code, NATIVE_NAMES.get(lang, ("", "")))[0] or code,
        "english_name": english_name or NATIVE_NAMES.get(code, NATIVE_NAMES.get(lang, ("", "")))[1],
        "authors": [], "app_version": __version__,
        "thousands_separator": english.thousands_separator,
        "notes": notes,
        "strings": dict(english.strings),
    }


def create_template(code: str, folder: str | Path | None = None, overwrite: bool = False) -> Path:
    """Scrive ``FileShift-i18n-<codice>.json`` partendo dall'inglese; restituisce il percorso."""
    data = template_data(code)
    folder = Path(folder) if folder else user_lang_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{FILE_PREFIX}{data['language']}.json"
    if path.exists() and not overwrite:
        raise CatalogError(f"{path} already exists")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


@dataclass(slots=True)
class CheckReport:
    catalog: Catalog
    missing: list[str]
    obsolete: list[str]
    untranslated: list[str]        # identici all'inglese (spesso da tradurre)

    @property
    def coverage(self) -> float:
        reference = discover()[FALLBACK_LANG].strings
        if not reference or self.catalog.code == FALLBACK_LANG:
            return 1.0
        strings = self.catalog.strings
        return sum(1 for k, en in reference.items()
                   if _is_translated(k, en, strings.get(k))) / len(reference)


def check_catalog(path: str | Path) -> CheckReport:
    """Confronta un file di traduzione con l'inglese incluso nel programma."""
    cat = load_catalog(path)
    reference = discover()[FALLBACK_LANG].strings
    missing = [k for k in reference if k not in cat.strings]
    obsolete = [k for k in cat.strings if k not in reference]
    same = [k for k, v in cat.strings.items()
            if cat.code != FALLBACK_LANG and k in reference and not _is_translated(k, reference[k], v)]
    return CheckReport(cat, missing, obsolete, same)
