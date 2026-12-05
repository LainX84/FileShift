"""5. Replace — sostituisce testo, wildcard o regex (con gruppi di cattura e tag)."""
from __future__ import annotations

from ..i18n import _
from ..matching import compile_pattern, convert_dollar_groups, make_replacer, substitute
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register
from ..tags import Template
from ._common import MATCH_FIELDS


@register
class ReplaceMethod(RenameMethod):
    TYPE = "replace"
    NUMBER = 5
    LABEL = "Sostituisci"
    SHORT = "Sostituisci"
    DESCRIPTION = "Sostituisce una parte del nome. Con Regex: gruppi \\1, $1, ${nome}; " \
                  "la sostituzione accetta anche i tag."
    FIELDS = (
        FieldSpec("find", "Trova", "str", "", tooltip="Testo, wildcard (* ?) o regex"),
        FieldSpec("replace", "Sostituisci con", "template", "",
                  tooltip="Regex: \\1, \\g<nome>, $1, ${nome}. Accetta i tag, es. <Dir>"),
        *MATCH_FIELDS,
        APPLY_TO,
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._rx = compile_pattern(self.find, self.match_mode, self.case_sensitive) \
            if self.find else None
        self._tpl = Template(self.replace)
        self._static = make_replacer(self.replace, self.match_mode) if self._tpl.is_static else None

    @property
    def meta_groups(self) -> set[str]:
        return Template(self.replace).meta_groups

    def _replacer(self, ctx):
        if self._static is not None:
            return self._static
        if self.match_mode != "regex":
            return make_replacer(self._tpl.render(ctx), "literal")
        # i valori dei tag non devono diventare riferimenti a gruppi
        text = self._tpl.render(ctx, escape=lambda v: v.replace("\\", "\\\\"))
        template = convert_dollar_groups(text)
        return lambda m: m.expand(template)

    def apply(self, stem, ext, ctx):
        if self._rx is None:
            return stem, ext
        repl = self._replacer(ctx)
        return self.on_parts(stem, ext, lambda s: substitute(self._rx, s, repl, self.occurrence))

    def describe(self) -> str:
        kind = {"regex": "Regex", "wildcard": "Wildcard"}.get(self.match_mode, _("Sostituisci"))
        return f"{kind}: “{self.find}” → “{self.replace}”{self.target_label()}"
