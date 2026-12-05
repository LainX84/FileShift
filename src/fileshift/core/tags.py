"""Motore dei tag dinamici: ``<Name>``, ``<Dir>``, ``<Counter:001>``, ``<EXIF:...>`` ...

Un ``Template`` viene compilato una volta per batch e reso per ogni file.
Gli spazi nel nome del tag sono ignorati (``<Inc NrDir:001>`` come in Advanced
Renamer); i nomi non distinguono maiuscole/minuscole; i tag sconosciuti restano
testo letterale. I tag di metadati leggono i file solo quando vengono resi.
"""
from __future__ import annotations

import re
import string
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from . import metadata
from .i18n import N_

if TYPE_CHECKING:  # pragma: no cover
    from .rules import RuleContext

TAG_RE = re.compile(r"<([A-Za-z][A-Za-z0-9 ]*)(?::([^<>]*))?>")
META_TAGS = {"exif": "exif", "xmp": "xmp", "gps": "gps", "id3": "audio", "audio": "audio",
             "video": "video"}

TAGS_HELP: list[tuple[str, str, str]] = [
    # (categoria, tag, descrizione)
    (N_("Base"), "<Name>", N_("Nome originale senza estensione")),
    (N_("Base"), "<Ext>", N_("Estensione originale (senza punto)")),
    (N_("Base"), "<FullName>", N_("Nome originale completo")),
    (N_("Base"), "<Current>", N_("Nome corrente (risultato dei metodi precedenti)")),
    (N_("Base"), "<Word:1>", N_("N-esima parola del nome (negativo = dalla fine)")),
    (N_("Base"), "<Type>", N_("file o cartella")),
    (N_("Cartelle"), "<Dir>", N_("Nome della cartella padre (alias <Folder>)")),
    (N_("Cartelle"), "<Dir:2>", N_("Nome della cartella di 2 livelli sopra")),
    (N_("Cartelle"), "<RelPath>", N_("Percorso relativo alla cartella di scansione")),
    (N_("Contatori"), "<Counter:001>", N_("Contatore globale: inizio e padding (alias <IncNr>)")),
    (N_("Contatori"), "<Counter:10,5>", N_("Contatore con inizio 10 e passo 5")),
    (N_("Contatori"), "<DirCounter:001>", N_("Contatore che riparte in ogni cartella (alias <IncNrDir>)")),
    (N_("Contatori"), "<IncAlpha>", N_("Lettera progressiva (a, b, ... aa)")),
    (N_("Contatori"), "<NumFiles>", N_("Elementi della cartella nella lista")),
    (N_("Contatori"), "<NumItems>", N_("Elementi totali nella lista")),
    (N_("Data/ora"), "<Date:%Y-%m-%d>", N_("Data di modifica (formato strftime)")),
    (N_("Data/ora"), "<Created:%Y-%m-%d>", N_("Data di creazione")),
    (N_("Data/ora"), "<Accessed:%Y-%m-%d>", N_("Data di ultimo accesso")),
    (N_("Data/ora"), "<Now:%Y%m%d_%H%M%S>", N_("Data/ora attuale")),
    (N_("File"), "<Size>", N_("Dimensione in byte (<Size:KB>, <Size:MB>)")),
    (N_("EXIF"), "<EXIF:DateTimeOriginal:%Y-%m-%d_%H%M%S>", N_("Data di scatto")),
    (N_("EXIF"), "<EXIF:Model>", N_("Modello fotocamera")),
    (N_("EXIF"), "<EXIF:Make>", N_("Produttore")),
    (N_("EXIF"), "<EXIF:ISOSpeedRatings>", N_("ISO")),
    (N_("EXIF"), "<EXIF:Width>", N_("Larghezza immagine (anche <EXIF:Height>)")),
    (N_("XMP"), "<XMP:Rating>", N_("Valutazione (stelle)")),
    (N_("XMP"), "<XMP:Label>", N_("Etichetta colore")),
    (N_("XMP"), "<XMP:Title>", N_("Titolo")),
    (N_("XMP"), "<XMP:Subject>", N_("Parole chiave")),
    (N_("XMP"), "<XMP:CreateDate:%Y-%m-%d>", N_("Data di creazione XMP")),
    (N_("GPS"), "<GPS:Lat>", N_("Latitudine decimale (<GPS:Lat:4> = 4 decimali)")),
    (N_("GPS"), "<GPS:Lon>", N_("Longitudine decimale")),
    (N_("GPS"), "<GPS:LatLon>", N_("Coordinate lat,lon")),
    (N_("GPS"), "<GPS:Alt>", N_("Altitudine in metri")),
    (N_("Audio"), "<ID3:Artist>", N_("Artista")),
    (N_("Audio"), "<ID3:Title>", N_("Titolo")),
    (N_("Audio"), "<ID3:Album>", N_("Album")),
    (N_("Audio"), "<ID3:Year>", N_("Anno")),
    (N_("Audio"), "<ID3:Track:2>", N_("Numero traccia con padding")),
    (N_("Audio"), "<ID3:Genre>", N_("Genere")),
    (N_("Audio"), "<ID3:Duration>", N_("Durata hh-mm-ss (:s secondi, :ms min-sec)")),
    (N_("Video"), "<Video:Duration>", N_("Durata hh-mm-ss (:s secondi)")),
    (N_("Video"), "<Video:Resolution>", N_("Risoluzione, es. 1920x1080")),
    (N_("Video"), "<Video:Width>", N_("Larghezza (anche <Video:Height>)")),
    (N_("Video"), "<Video:Codec>", N_("Codec video")),
    (N_("Video"), "<Video:FPS>", N_("Fotogrammi al secondo")),
    (N_("Video"), "<Video:Created:%Y-%m-%d>", N_("Data di creazione del video")),
]


def alpha(n: int, upper: bool) -> str:
    """0 -> a, 25 -> z, 26 -> aa ..."""
    letters = string.ascii_uppercase if upper else string.ascii_lowercase
    out = ""
    n += 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = letters[rem] + out
    return out


def counter(arg: str | None, index: int) -> str:
    """``arg`` "001" (inizio 1, padding 3) oppure "001,2" (passo 2)."""
    start_s, step = (arg or "1"), 1
    if "," in start_s:
        start_s, step_s = start_s.split(",", 1)
        try:
            step = int(step_s)
        except ValueError:
            step = 1
    start_s = start_s.strip() or "1"
    try:
        start = int(start_s)
    except ValueError:
        start = 1
    pad = len(start_s.lstrip("-"))
    value = start + index * step
    return ("-" if value < 0 else "") + str(abs(value)).zfill(pad)


_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def fmt_time(ts: float | datetime, fmt: str | None) -> str:
    dt = ts if isinstance(ts, datetime) else datetime.fromtimestamp(ts)
    try:
        return dt.strftime(fmt or "%Y-%m-%d")
    except ValueError:
        return dt.strftime("%Y-%m-%d")


def _type(ctx: RuleContext) -> str:
    from .i18n import _
    return _("cartella") if ctx.item.is_dir else "file"


def _folder(ctx: RuleContext, arg: str | None) -> str:
    try:
        levels = max(1, int(arg)) if arg else 1
    except ValueError:
        levels = 1
    parts = [p for p in re.split(r"[/\\]+", ctx.item.directory) if p]
    return parts[-levels] if levels <= len(parts) else ""


def _relpath(ctx: RuleContext, _arg) -> str:
    import os
    it = ctx.item
    if not it.root:
        return ""
    rel = os.path.relpath(it.directory, it.root)
    return "" if rel == "." else rel.replace(os.sep, "_")


def _size(ctx: RuleContext, arg: str | None) -> str:
    unit, size = (arg or "").lower(), ctx.item.size
    if unit == "kb":
        return str(round(size / 1024))
    if unit == "mb":
        return f"{size / 1048576:.1f}"
    return str(size)


def _word(ctx: RuleContext, arg: str | None) -> str:
    words = _WORD_RE.findall(ctx.orig_stem)
    try:
        n = int(arg or "1")
    except ValueError:
        n = 1
    try:
        return words[n - 1 if n > 0 else n]
    except IndexError:
        return ""


def _meta_tag(group: str, fmt: Callable[[dict, str, str | None], str]):
    def tag(ctx: RuleContext, arg: str | None) -> str:
        if not arg:
            return ""
        key, _sep, rest = arg.partition(":")
        return fmt(ctx.meta(group), key.strip(), rest or None)
    return tag


TAG_FUNCS: dict[str, Callable[[RuleContext, str | None], str]] = {
    "name": lambda c, a: c.orig_stem,
    "ext": lambda c, a: c.orig_ext,
    "fullname": lambda c, a: c.item.name,
    "current": lambda c, a: c.current_stem,
    "curname": lambda c, a: c.current_stem,
    "type": lambda c, a: _type(c),
    "dir": _folder, "folder": _folder, "foldername": _folder,
    "relpath": _relpath,
    "counter": lambda c, a: counter(a, c.global_index),
    "incnr": lambda c, a: counter(a, c.global_index),
    "dircounter": lambda c, a: counter(a, c.folder_index),
    "incnrdir": lambda c, a: counter(a, c.folder_index),
    "incalpha": lambda c, a: alpha(c.global_index, upper=bool(a) and a[:1].isupper()),
    "numfiles": lambda c, a: str(c.folder_count),
    "numitems": lambda c, a: str(c.total),
    "count": lambda c, a: str(c.total),
    "date": lambda c, a: fmt_time(c.item.mtime, a),
    "modified": lambda c, a: fmt_time(c.item.mtime, a),
    "created": lambda c, a: fmt_time(c.item.ctime or c.item.mtime, a),
    "accessed": lambda c, a: fmt_time(c.item.atime or c.item.mtime, a),
    "now": lambda c, a: fmt_time(c.now, a),
    "size": _size,
    "word": _word,
    "exif": _meta_tag("exif", metadata.exif_value),
    "xmp": _meta_tag("xmp", metadata.xmp_value),
    "gps": _meta_tag("gps", metadata.gps_value),
    "id3": _meta_tag("audio", metadata.audio_value),
    "audio": _meta_tag("audio", metadata.audio_value),
    "video": _meta_tag("video", metadata.video_value),
}


def tag_value(tag: str, arg: str | None, ctx: RuleContext) -> str | None:
    func = TAG_FUNCS.get(tag)
    return None if func is None else func(ctx, arg)


class Template:
    """Testo con tag, compilato una volta e reso per ogni file."""

    __slots__ = ("text", "_parts", "meta_groups")

    def __init__(self, text: str) -> None:
        self.text = text or ""
        self._parts: list[str | tuple[str, str | None, str]] = []
        self.meta_groups: set[str] = set()
        pos = 0
        for m in TAG_RE.finditer(self.text):
            if m.start() > pos:
                self._parts.append(self.text[pos:m.start()])
            tag = m.group(1).replace(" ", "").lower()
            if tag in META_TAGS:
                self.meta_groups.add(META_TAGS[tag])
            self._parts.append((tag, m.group(2), m.group(0)))
            pos = m.end()
        if pos < len(self.text):
            self._parts.append(self.text[pos:])

    @property
    def is_static(self) -> bool:
        return all(isinstance(p, str) for p in self._parts)

    @property
    def uses_meta(self) -> bool:
        return bool(self.meta_groups)

    def render(self, ctx: RuleContext, escape: Callable[[str], str] | None = None) -> str:
        out = []
        for part in self._parts:
            if isinstance(part, str):
                out.append(part)
                continue
            value = tag_value(part[0], part[1], ctx)
            if value is None:
                out.append(part[2])
            else:
                out.append(escape(value) if escape else value)
        return "".join(out)


def render_for_item(template: str | Template, item, now: datetime | None = None) -> str:
    """Rende un modello per un singolo elemento (colonna "Info" dell'anteprima).

    I contatori valgono 0: la colonna serve a ispezionare nomi e metadati.
    """
    from .models import split_name
    from .rules import RuleContext
    tpl = template if isinstance(template, Template) else Template(template)
    stem, ext = split_name(item.name, item.is_dir)
    ctx = RuleContext(item, stem, ext, now=now or datetime.now(), current_stem=stem)
    try:
        return tpl.render(ctx)
    except Exception as exc:  # noqa: BLE001 - mai bloccare il disegno della tabella
        return f"⚠ {exc}"
