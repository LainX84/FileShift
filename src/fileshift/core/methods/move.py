"""7. Move part — estrae una sottostringa (posizione o pattern) e la sposta altrove."""
from __future__ import annotations

import re

from ..i18n import _
from ..matching import MATCH_MODES, compile_pattern, find
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register

_EDGE = " -_."


@register
class MoveMethod(RenameMethod):
    TYPE = "move"
    NUMBER = 7
    LABEL = "Sposta parte"
    SHORT = "Sposta parte"
    DESCRIPTION = "Estrae una parte del nome (per posizione o tramite testo/wildcard/regex) " \
                  "e la sposta all'inizio, alla fine o a un indice."
    FIELDS = (
        FieldSpec("source", "Parte da spostare", "choice", "pattern",
                  (("pattern", "Trovata da pattern"), ("position", "Per posizione"))),
        FieldSpec("pattern", "Pattern", "str", "", show_if=("source", ("pattern",)),
                  tooltip="Es. regex \\d{4}-\\d{2}-\\d{2} per spostare una data"),
        FieldSpec("match_mode", "Tipo di ricerca", "choice", "regex", MATCH_MODES,
                  show_if=("source", ("pattern",))),
        FieldSpec("case_sensitive", "Maiuscole/minuscole esatte", "bool", False,
                  show_if=("source", ("pattern",))),
        FieldSpec("start", "Posizione iniziale", "int", 0, minimum=0, maximum=10000,
                  show_if=("source", ("position",))),
        FieldSpec("count", "Numero caratteri", "int", 1, minimum=1, maximum=10000,
                  show_if=("source", ("position",))),
        FieldSpec("target", "Sposta", "choice", "end",
                  (("start", "All'inizio"), ("end", "Alla fine"), ("index", "Alla posizione"))),
        FieldSpec("target_index", "Posizione di arrivo", "int", 0, minimum=0, maximum=10000,
                  show_if=("target", ("index",))),
        FieldSpec("separator", "Separatore", "str", " ",
                  tooltip="Inserito tra la parte spostata e il resto"),
        FieldSpec("clean", "Pulisci separatori rimasti", "bool", True,
                  tooltip="Rimuove spazi/trattini doppi o ai bordi dopo l'estrazione"),
        APPLY_TO,
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._rx = compile_pattern(self.pattern, self.match_mode, self.case_sensitive) \
            if self.source == "pattern" and self.pattern else None

    def _move(self, s: str) -> str:
        if self.source == "pattern":
            m = find(self._rx, s) if self._rx else None
            if m is None or m.start() == m.end():
                return s
            start, stop = m.start(), m.end()
        else:
            start = min(max(0, int(self.start)), len(s))
            stop = min(len(s), start + max(1, int(self.count)))
            if start >= stop:
                return s
        part, rest = s[start:stop], s[:start] + s[stop:]
        if self.clean:
            rest = re.sub(r"([ _\-.])\1+", r"\1", rest)
            rest = re.sub(r"\s+-\s+-\s+", " - ", rest).strip(_EDGE)
            part = part.strip(" ")
        sep = self.separator
        if self.target == "start":
            return f"{part}{sep}{rest}" if rest else part
        if self.target == "end":
            return f"{rest}{sep}{part}" if rest else part
        idx = min(int(self.target_index), len(rest))
        return rest[:idx] + part + rest[idx:]

    def apply(self, stem, ext, ctx):
        return self.on_parts(stem, ext, self._move)

    def describe(self) -> str:
        what = f"“{self.pattern}”" if self.source == "pattern" else \
            _("car. {start}+{count}").format(start=self.start, count=self.count)
        where = {"start": _("all'inizio"), "end": _("alla fine")}.get(
            self.target, _("in pos. {n}").format(n=self.target_index))
        return _("Sposta {what} {where}").format(what=what, where=where) + self.target_label()
