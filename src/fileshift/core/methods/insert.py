"""6. Add / Insert — inserisce testo (anche con tag) all'inizio, alla fine o a un indice."""
from __future__ import annotations

from ..i18n import _
from ..matching import compile_pattern, find
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register
from ..tags import Template


@register
class InsertMethod(RenameMethod):
    TYPE = "insert"
    NUMBER = 6
    LABEL = "Inserisci testo"
    SHORT = "Inserisci"
    DESCRIPTION = "Aggiunge testo (anche con tag) all'inizio, alla fine, a una posizione " \
                  "oppure prima/dopo un testo trovato."
    FIELDS = (
        FieldSpec("text", "Testo", "template", "", tooltip="Supporta i tag, es. <Dir>_"),
        FieldSpec("where", "Dove", "choice", "start",
                  (("start", "All'inizio"), ("end", "Alla fine"), ("index", "Alla posizione"),
                   ("before", "Prima del testo"), ("after", "Dopo il testo"))),
        FieldSpec("position", "Posizione", "int", 0, minimum=0, maximum=10000,
                  show_if=("where", ("index",))),
        FieldSpec("from_end", "Conta dalla fine", "bool", False, show_if=("where", ("index",))),
        FieldSpec("anchor", "Testo di riferimento", "str", "", show_if=("where", ("before", "after"))),
        APPLY_TO,
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._tpl = Template(self.text)
        self._anchor = compile_pattern(self.anchor, "literal") if self.anchor else None

    @property
    def meta_groups(self) -> set[str]:
        return Template(self.text).meta_groups

    def _index(self, s: str) -> int | None:
        if self.where == "start":
            return 0
        if self.where == "end":
            return len(s)
        if self.where in ("before", "after"):
            m = find(self._anchor, s) if self._anchor else None
            if m is None:
                return None
            return m.start() if self.where == "before" else m.end()
        pos = max(0, min(int(self.position), len(s)))
        return len(s) - pos if self.from_end else pos

    def apply(self, stem, ext, ctx):
        text = self._tpl.render(ctx)

        def ins(s: str) -> str:
            idx = self._index(s)
            return s if idx is None else s[:idx] + text + s[idx:]

        return self.on_parts(stem, ext, ins)

    def describe(self) -> str:
        where = {"start": _("all'inizio"), "end": _("alla fine"),
                 "before": _("prima di “{text}”").format(text=self.anchor),
                 "after": _("dopo “{text}”").format(text=self.anchor)}.get(
            self.where, (_("pos. {n} dalla fine") if self.from_end else _("pos. {n}")).format(
                n=self.position))
        return _("Inserisci “{text}” {where}").format(text=self.text, where=where) + \
            self.target_label()
