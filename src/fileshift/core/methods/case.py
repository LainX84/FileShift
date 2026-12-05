"""2. Change case — minuscolo, MAIUSCOLO, Title Case, Sentence case..."""
from __future__ import annotations

import re
from collections.abc import Callable

from ..i18n import _
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register

_TITLE_RE = re.compile(r"(^|[\s_\-.(\[{])(\w)")


def to_title(s: str) -> str:
    return _TITLE_RE.sub(lambda m: m.group(1) + m.group(2).upper(), s.lower())


def to_sentence(s: str) -> str:
    s = s.lower()
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.upper() + s[i + 1:]
    return s


def first_upper(s: str) -> str:
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.upper() + s[i + 1:]
    return s


CASE_FUNCS: dict[str, Callable[[str], str]] = {
    "lower": str.lower,
    "upper": str.upper,
    "title": to_title,
    "sentence": to_sentence,
    "first": first_upper,
    "invert": str.swapcase,
}


@register
class CaseMethod(RenameMethod):
    TYPE = "case"
    NUMBER = 2
    LABEL = "Maiuscole/minuscole"
    SHORT = "Maiusc./minusc."
    DESCRIPTION = "Cambia maiuscole/minuscole del nome, dell'estensione o di entrambi."
    FIELDS = (
        FieldSpec("mode", "Modalità", "choice", "title",
                  (("lower", "minuscolo"), ("upper", "MAIUSCOLO"), ("title", "Title Case"),
                   ("sentence", "Sentence case"), ("first", "Prima lettera maiuscola"),
                   ("invert", "iNVERTI"))),
        APPLY_TO,
        FieldSpec("ext_mode", "Estensione", "choice", "keep",
                  (("keep", "Non modificare"), ("lower", "minuscola"), ("upper", "MAIUSCOLA")),
                  tooltip="Gestione aggiuntiva dell'estensione quando si agisce sul nome",
                  show_if=("apply_to", ("name",))),
    )

    def apply(self, stem, ext, ctx):
        stem, ext = self.on_parts(stem, ext, CASE_FUNCS.get(self.mode, to_title))
        if self.apply_to == "name" and self.ext_mode != "keep":
            ext = ext.lower() if self.ext_mode == "lower" else ext.upper()
        return stem, ext

    def describe(self) -> str:
        labels = dict(self.FIELDS[0].choices)
        extra = {"lower": _(", est. minuscola"), "upper": _(", est. MAIUSCOLA")}.get(
            self.ext_mode if self.apply_to == "name" else "", "")
        return f"{_('Case')}: {_(labels.get(self.mode, self.mode))}{self.target_label()}{extra}"
