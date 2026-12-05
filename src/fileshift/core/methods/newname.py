"""1. New name with Tags — ricostruisce il nome da un modello con tag."""
from __future__ import annotations

from ..i18n import _
from ..models import split_name
from ..rules import FieldSpec, RenameMethod, register
from ..tags import Template


@register
class NewNameMethod(RenameMethod):
    TYPE = "newname"
    NUMBER = 1
    LABEL = "Nuovo nome con tag"
    SHORT = "Nuovo nome"
    DESCRIPTION = "Costruisce il nuovo nome da un modello con tag dinamici (<Name>, <Dir>, <Counter:001>...)."
    FIELDS = (
        FieldSpec("template", "Nuovo nome", "template", "<Name>",
                  tooltip="Esempio: <Dir> - <DirCounter:001>"),
        FieldSpec("apply_to", "Applica a", "choice", "name",
                  (("name", "Nome"), ("ext", "Estensione"), ("full", "Nome + estensione"))),
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self._tpl = Template(self.template)

    @property
    def meta_groups(self) -> set[str]:
        return Template(self.template).meta_groups

    def apply(self, stem, ext, ctx):
        value = self._tpl.render(ctx)
        if self.apply_to == "ext":
            return stem, value.lstrip(".")
        if self.apply_to == "full":
            return split_name(value, ctx.item.is_dir)
        return value, ext

    def describe(self) -> str:
        return _("Nuovo nome: {template}").format(template=self.template) + self.target_label()
