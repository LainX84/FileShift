"""9. Replace list — più sostituzioni (tabella vecchio -> nuovo) in un solo metodo."""
from __future__ import annotations

import re

from ..i18n import _
from ..matching import MATCH_MODES, compile_pattern, make_replacer, substitute
from ..rules import APPLY_TO, FieldSpec, RenameMethod, RuleError, register

_SPLIT_RE = re.compile(r"\s*(?:->|=>|\t)\s*")


def parse_pairs(text: str) -> list[tuple[str, str]]:
    """Righe ``vecchio -> nuovo`` (anche ``=>`` o TAB). ``#`` = commento."""
    pairs = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip("\r")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = _SPLIT_RE.split(line, maxsplit=1)
        if len(parts) != 2:
            raise RuleError(_("riga {n}: usa il formato 'vecchio -> nuovo'").format(n=n))
        old, new = parts[0], parts[1]
        if old.startswith('"') and old.endswith('"') and len(old) >= 2:
            old = old[1:-1]
        if new.startswith('"') and new.endswith('"') and len(new) >= 2:
            new = new[1:-1]
        pairs.append((old, new))
    return pairs


@register
class ReplaceListMethod(RenameMethod):
    TYPE = "replace_list"
    NUMBER = 9
    LABEL = "Sostituisci da elenco"
    SHORT = "Sostituisci lista"
    DESCRIPTION = "Applica in sequenza più sostituzioni da una tabella 'vecchio -> nuovo' " \
                  "(testo, wildcard o regex). Usa le virgolette per spazi ai bordi."
    FIELDS = (
        FieldSpec("pairs", "Coppie (una per riga)", "text", "_ -> \" \"\nà -> a\n",
                  tooltip="Formato: vecchio -> nuovo   (anche => o TAB). # per i commenti"),
        FieldSpec("match_mode", "Tipo di ricerca", "choice", "literal", MATCH_MODES),
        FieldSpec("case_sensitive", "Maiuscole/minuscole esatte", "bool", False),
        APPLY_TO,
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._compiled = [(compile_pattern(old, self.match_mode, self.case_sensitive),
                           make_replacer(new, self.match_mode))
                          for old, new in parse_pairs(self.pairs) if old]

    def _apply(self, s: str) -> str:
        for rx, repl in self._compiled:
            s = substitute(rx, s, repl)
        return s

    def apply(self, stem, ext, ctx):
        return self.on_parts(stem, ext, self._apply)

    def describe(self) -> str:
        try:
            n = len(parse_pairs(self.pairs))
        except RuleError:
            n = "?"
        return _("Sostituisci da elenco ({n} coppie, {mode})").format(
            n=n, mode=self.match_mode) + self.target_label()
