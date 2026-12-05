"""10. Change file timestamp — imposta data di modifica/accesso/creazione.

Non cambia il nome: calcola i nuovi timestamp, mostrati in anteprima e applicati
durante l'esecuzione (in ogni modalità batch). La data di creazione si può
impostare su Windows e (se disponibile ``SetFile``) su macOS; su Linux non è
modificabile dal sistema operativo.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .. import metadata
from ..i18n import _
from ..rules import FieldSpec, ItemError, RenameMethod, RuleError, register
from ..tags import Template

SOURCES = (
    ("exif", "Data di scatto EXIF (o XMP/video)"),
    ("fixed", "Data/ora specifica"),
    ("now", "Data/ora attuale"),
    ("tag", "Da tag / modello"),
    ("modified", "Copia data di modifica"),
    ("created", "Copia data di creazione"),
)


def parse_user_datetime(text: str) -> datetime:
    dt = metadata.parse_date(text.strip())
    if dt is None:
        raise ValueError(text)
    return dt


@register
class TimestampMethod(RenameMethod):
    TYPE = "timestamp"
    NUMBER = 10
    LABEL = "Data/ora del file"
    SHORT = "Data/ora file"
    DESCRIPTION = "Cambia data di modifica, accesso o creazione: da una data fissa, " \
                  "dall'ora attuale, da EXIF o da un modello con tag. Il nome non cambia."
    FIELDS = (
        FieldSpec("source", "Origine", "choice", "exif", SOURCES),
        FieldSpec("fixed", "Data/ora", "datetime", "2024-01-01 12:00:00",
                  tooltip="Formato AAAA-MM-GG HH:MM:SS", show_if=("source", ("fixed",))),
        FieldSpec("template", "Modello", "template", "<EXIF:DateTimeOriginal:%Y-%m-%d %H:%M:%S>",
                  show_if=("source", ("tag",))),
        FieldSpec("template_format", "Formato del risultato", "str", "%Y-%m-%d %H:%M:%S",
                  tooltip="Formato strptime del testo prodotto dal modello",
                  show_if=("source", ("tag",))),
        FieldSpec("offset_minutes", "Correzione (minuti)", "int", 0, minimum=-525600, maximum=525600,
                  tooltip="Es. +60 per correggere il fuso della fotocamera"),
        FieldSpec("set_modified", "Imposta data di modifica", "bool", True),
        FieldSpec("set_accessed", "Imposta data di accesso", "bool", False),
        FieldSpec("set_created", "Imposta data di creazione (Windows/macOS)", "bool", False),
        FieldSpec("if_missing", "Se la data manca", "choice", "skip",
                  (("skip", "Lascia invariato"), ("error", "Segnala come errore"))),
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._fixed = None
        if self.source == "fixed":
            try:
                self._fixed = parse_user_datetime(self.fixed)
            except ValueError as exc:
                raise RuleError(_("data non valida: {value}").format(value=repr(self.fixed))) from exc
        self._tpl = Template(self.template)
        if not (self.set_modified or self.set_accessed or self.set_created):
            raise RuleError(_("seleziona almeno una data da impostare"))

    @property
    def meta_groups(self) -> set[str]:
        if self.source == "exif":
            return {"exif"}
        if self.source == "tag":
            return Template(self.template).meta_groups
        return set()

    def _source_datetime(self, ctx) -> datetime | None:
        it = ctx.item
        if self.source == "fixed":
            return self._fixed
        if self.source == "now":
            return ctx.now
        if self.source == "modified":
            return datetime.fromtimestamp(it.mtime)
        if self.source == "created":
            return datetime.fromtimestamp(it.ctime or it.mtime)
        if self.source == "exif":
            exif = ctx.meta("exif")
            for key in ("datetimeoriginal", "datetimedigitized", "datetime"):
                dt = metadata.parse_date(exif.get(key))
                if dt:
                    return dt
            for group, key in (("xmp", "datetimeoriginal"), ("xmp", "createdate"),
                               ("video", "created")):
                dt = metadata.parse_date(ctx.meta(group).get(key))
                if dt:
                    return dt
            return None
        text = self._tpl.render(ctx).strip()
        if not text:
            return None
        try:
            return datetime.strptime(text, self.template_format)
        except ValueError:
            return metadata.parse_date(text)

    def apply(self, stem, ext, ctx):
        dt = self._source_datetime(ctx)
        if dt is None:
            if self.if_missing == "error":
                raise ItemError(_("Data non disponibile per questo file"))
            return stem, ext
        if self.offset_minutes:
            dt += timedelta(minutes=int(self.offset_minutes))
        try:
            ts = dt.timestamp()
        except (OverflowError, OSError, ValueError) as exc:
            raise ItemError(_("Data non valida: {value}").format(value=dt)) from exc
        old = ctx.timestamps or (None, None, None)
        ctx.timestamps = (ts if self.set_modified else old[0],
                          ts if self.set_accessed else old[1],
                          ts if self.set_created else old[2])
        return stem, ext

    def describe(self) -> str:
        which = [_(w) for w, on in (("modifica", self.set_modified), ("accesso", self.set_accessed),
                                    ("creazione", self.set_created)) if on]
        src = _(dict(SOURCES).get(self.source, self.source))
        if self.source == "fixed":
            src = self.fixed
        off = f" {int(self.offset_minutes):+d} min" if self.offset_minutes else ""
        return _("Data {which} ← {source}").format(which="/".join(which) or "—", source=src) + off
