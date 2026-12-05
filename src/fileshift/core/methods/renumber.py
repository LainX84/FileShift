"""12. Renumbering — numerazione progressiva o rinumerazione dei numeri già presenti."""
from __future__ import annotations

import re

from ..i18n import _
from ..rules import FieldSpec, RenameMethod, register

_NUM_RE = re.compile(r"\d+")


def pad(value: int, width: int) -> str:
    return ("-" if value < 0 else "") + str(abs(value)).zfill(max(0, width))


@register
class RenumberMethod(RenameMethod):
    TYPE = "renumber"
    NUMBER = 12
    LABEL = "Numerazione"
    SHORT = "Numerazione"
    DESCRIPTION = "Aggiunge un numero progressivo (inizio, passo, zeri, reset per cartella) " \
                  "oppure riformatta i numeri già presenti nel nome."
    FIELDS = (
        FieldSpec("mode", "Modalità", "choice", "sequence",
                  (("sequence", "Numero progressivo"), ("existing", "Rinumera numeri esistenti"))),
        FieldSpec("placement", "Posizione", "choice", "prefix",
                  (("prefix", "Prefisso"), ("suffix", "Suffisso"), ("replace", "Sostituisci nome"),
                   ("index", "Alla posizione")), show_if=("mode", ("sequence",))),
        FieldSpec("index", "Posizione", "int", 0, minimum=0, maximum=10000,
                  show_if=("placement", ("index",))),
        FieldSpec("start", "Inizio", "int", 1, show_if=("mode", ("sequence",))),
        FieldSpec("step", "Passo", "int", 1, show_if=("mode", ("sequence",))),
        FieldSpec("padding", "Cifre (zeri iniziali)", "int", 3, minimum=0, maximum=12),
        FieldSpec("separator", "Separatore", "str", "_", show_if=("mode", ("sequence",))),
        FieldSpec("prefix_text", "Testo prima del numero", "str", ""),
        FieldSpec("suffix_text", "Testo dopo il numero", "str", ""),
        FieldSpec("reset", "Contatore", "choice", "global",
                  (("global", "Globale"), ("folder", "Riparte per cartella")),
                  show_if=("mode", ("sequence",))),
        FieldSpec("which", "Quale numero", "choice", "first",
                  (("first", "Primo"), ("last", "Ultimo"), ("all", "Tutti")),
                  show_if=("mode", ("existing",))),
        FieldSpec("offset", "Aggiungi (offset)", "int", 0, show_if=("mode", ("existing",)),
                  tooltip="Es. -1 per far partire da 0 una serie che inizia da 1"),
    )

    def number(self, ctx) -> str:
        idx = ctx.folder_index if self.reset == "folder" else ctx.global_index
        value = int(self.start) + idx * int(self.step)
        return f"{self.prefix_text}{pad(value, int(self.padding))}{self.suffix_text}"

    def _existing(self, s: str) -> str:
        def fmt(m: re.Match) -> str:
            return f"{self.prefix_text}{pad(int(m.group()) + int(self.offset), int(self.padding))}" \
                   f"{self.suffix_text}"
        if self.which == "all":
            return _NUM_RE.sub(fmt, s)
        matches = list(_NUM_RE.finditer(s))
        if not matches:
            return s
        m = matches[0] if self.which == "first" else matches[-1]
        return s[:m.start()] + fmt(m) + s[m.end():]

    def apply(self, stem, ext, ctx):
        if self.mode == "existing":
            return self._existing(stem), ext
        num = self.number(ctx)
        sep = self.separator
        if self.placement == "replace":
            return num, ext
        if self.placement == "suffix":
            return f"{stem}{sep}{num}", ext
        if self.placement == "index":
            i = min(int(self.index), len(stem))
            return stem[:i] + num + stem[i:], ext
        return f"{num}{sep}{stem}", ext

    def describe(self) -> str:
        if self.mode == "existing":
            choices = dict(next(f for f in self.FIELDS if f.key == "which").choices)
            which = _(choices.get(self.which, self.which)).lower()
            return _("Rinumera numeri ({which}) a {n} cifre").format(which=which, n=self.padding) + \
                (f", {int(self.offset):+d}" if self.offset else "")
        sample = pad(int(self.start), int(self.padding))
        reset = _(" per cartella") if self.reset == "folder" else ""
        where = {"prefix": _("prefisso"), "suffix": _("suffisso"), "replace": _("nome"),
                 "index": _("pos. {n}").format(n=self.index)}[self.placement]
        return _("Numerazione {sample} (+{step}) come {where}").format(
            sample=sample, step=self.step, where=where) + reset
