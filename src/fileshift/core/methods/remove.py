"""3. Remove / Delete part — rimuove caratteri per posizione e lunghezza o intervallo."""
from __future__ import annotations

from ..i18n import _
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register


@register
class RemoveMethod(RenameMethod):
    TYPE = "remove"
    NUMBER = 3
    LABEL = "Rimuovi parte"
    SHORT = "Rimuovi parte"
    DESCRIPTION = "Elimina una porzione del nome indicando posizione iniziale e lunghezza, " \
                  "oppure un intervallo di indici."
    FIELDS = (
        FieldSpec("mode", "Modalità", "choice", "count",
                  (("count", "Posizione + lunghezza"), ("range", "Intervallo (da…a)"))),
        FieldSpec("position", "Posizione", "int", 0, minimum=0, maximum=10000,
                  tooltip="Indice del primo carattere (0 = primo)"),
        FieldSpec("count", "Numero caratteri", "int", 1, minimum=0, maximum=10000,
                  show_if=("mode", ("count",))),
        FieldSpec("end", "Fino all'indice (escluso)", "int", 1, minimum=0, maximum=10000,
                  show_if=("mode", ("range",))),
        FieldSpec("from_end", "Conta dalla fine", "bool", False),
        APPLY_TO,
    )

    def _cut(self, s: str) -> str:
        n = len(s)
        pos = max(0, int(self.position))
        length = max(0, int(self.count)) if self.mode == "count" else max(0, int(self.end) - pos)
        if self.from_end:
            stop = max(0, n - pos)
            start = max(0, stop - length)
        else:
            start = min(pos, n)
            stop = min(n, start + length)
        return s[:start] + s[stop:]

    def apply(self, stem, ext, ctx):
        return self.on_parts(stem, ext, self._cut)

    def describe(self) -> str:
        side = _("dalla fine") if self.from_end else _("dall'inizio")
        if self.mode == "range":
            text = _("Rimuovi indici {start}–{end} {side}").format(
                start=self.position, end=self.end, side=side)
        else:
            text = _("Rimuovi {count} car. dalla pos. {pos} {side}").format(
                count=self.count, pos=self.position, side=side)
        return text + self.target_label()
