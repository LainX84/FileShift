"""13. Swap — scambia due parti del nome, oppure i nomi di due file a coppie."""
from __future__ import annotations

from ..i18n import _
from ..matching import compile_pattern
from ..models import split_name
from ..rules import FieldSpec, RenameMethod, register


@register
class SwapMethod(RenameMethod):
    TYPE = "swap"
    NUMBER = 13
    LABEL = "Scambia"
    SHORT = "Scambia"
    DESCRIPTION = "Scambia le due parti del nome attorno a un separatore (es. 'Artista - Titolo' " \
                  "→ 'Titolo - Artista') oppure scambia i nomi tra file consecutivi a coppie " \
                  "(eseguito in sicurezza tramite nome temporaneo)."
    FIELDS = (
        FieldSpec("mode", "Modalità", "choice", "parts",
                  (("parts", "Parti del nome"), ("pairs", "Nomi tra file a coppie (1↔2, 3↔4…)"))),
        FieldSpec("separator", "Separatore", "str", " - ", show_if=("mode", ("parts",))),
        FieldSpec("use_regex", "Separatore è una regex", "bool", False, show_if=("mode", ("parts",))),
        FieldSpec("occurrence", "Dividi su", "choice", "first",
                  (("first", "Prima occorrenza"), ("last", "Ultima occorrenza")),
                  show_if=("mode", ("parts",))),
        FieldSpec("new_separator", "Nuovo separatore (vuoto = uguale)", "str", "",
                  show_if=("mode", ("parts",))),
        FieldSpec("keep_ext", "Mantieni la propria estensione", "bool", True,
                  show_if=("mode", ("pairs",))),
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._rx = compile_pattern(self.separator, "regex" if self.use_regex else "literal", True) \
            if self.separator else None

    def _swap_parts(self, s: str) -> str:
        if self._rx is None:
            return s
        matches = list(self._rx.finditer(s))
        matches = [m for m in matches if m.end() > m.start()]
        if not matches:
            return s
        m = matches[0] if self.occurrence == "first" else matches[-1]
        left, right = s[:m.start()], s[m.end():]
        sep = self.new_separator or m.group()
        return f"{right.strip()}{sep}{left.strip()}" if sep.strip() else f"{right}{sep}{left}"

    def apply(self, stem, ext, ctx):
        if self.mode == "parts":
            return self._swap_parts(stem), ext
        siblings = ctx.folder_items
        i = ctx.folder_index
        partner = i + 1 if i % 2 == 0 else i - 1
        if partner >= len(siblings):
            return stem, ext                       # elemento dispari senza coppia
        other = siblings[partner]
        o_stem, o_ext = split_name(other.name, other.is_dir)
        return (o_stem, ext) if self.keep_ext else (o_stem, o_ext)

    def describe(self) -> str:
        if self.mode == "pairs":
            return _("Scambia i nomi a coppie (1↔2, 3↔4…)")
        return _("Scambia parti attorno a “{sep}”").format(sep=self.separator)
