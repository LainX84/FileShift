"""4. Remove pattern — rimuove testo, wildcard o regex dal nome."""
from __future__ import annotations

import re

from ..i18n import _
from ..matching import compile_pattern, substitute
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register
from ._common import MATCH_FIELDS


@register
class RemovePatternMethod(RenameMethod):
    TYPE = "remove_pattern"
    NUMBER = 4
    LABEL = "Rimuovi pattern"
    SHORT = "Rimuovi pattern"
    DESCRIPTION = "Rimuove dal nome il testo che corrisponde a una stringa, wildcard o regex."
    FIELDS = (
        FieldSpec("pattern", "Pattern", "str", "", tooltip="Es. ' (copia)', '[*]', '\\s*\\(\\d+\\)'"),
        *MATCH_FIELDS,
        FieldSpec("collapse_spaces", "Comprimi spazi rimasti", "bool", True),
        APPLY_TO,
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._rx = compile_pattern(self.pattern, self.match_mode, self.case_sensitive) \
            if self.pattern else None

    def _remove(self, s: str) -> str:
        if self._rx is None:
            return s
        out = substitute(self._rx, s, lambda _m: "", self.occurrence)
        if self.collapse_spaces and out != s:
            out = re.sub(r" {2,}", " ", out).strip(" ")
        return out

    def apply(self, stem, ext, ctx):
        return self.on_parts(stem, ext, self._remove)

    def describe(self) -> str:
        return _("Rimuovi pattern “{pattern}” ({mode})").format(
            pattern=self.pattern, mode=self.match_mode) + self.target_label()
