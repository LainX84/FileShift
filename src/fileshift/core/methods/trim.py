"""11. Trim — spazi, caratteri indesiderati e lunghezza massima (nome o percorso)."""
from __future__ import annotations

import os
import re

from ..i18n import _
from ..models import join_name
from ..rules import APPLY_TO, FieldSpec, RenameMethod, register


@register
class TrimMethod(RenameMethod):
    TYPE = "trim"
    NUMBER = 11
    LABEL = "Pulisci / accorcia"
    SHORT = "Trim"
    DESCRIPTION = "Rimuove spazi e caratteri indesiderati, comprime gli spazi multipli e " \
                  "tronca il nome per rispettare una lunghezza massima del nome o del percorso."
    FIELDS = (
        FieldSpec("strip", "Spazi ai bordi", "choice", "both",
                  (("both", "Rimuovi a inizio e fine"), ("left", "Solo a inizio"),
                   ("right", "Solo a fine"), ("none", "Non rimuovere"))),
        FieldSpec("strip_chars", "Altri caratteri ai bordi", "str", "",
                  tooltip="Es. -_. rimuove questi caratteri all'inizio/fine"),
        FieldSpec("collapse_spaces", "Comprimi spazi multipli", "bool", True),
        FieldSpec("remove_chars", "Rimuovi ovunque i caratteri", "str", "",
                  tooltip="Ogni carattere elencato viene eliminato, es. #%&{}"),
        FieldSpec("max_length", "Lunghezza massima nome (0 = nessuna)", "int", 0,
                  minimum=0, maximum=255),
        FieldSpec("max_path", "Lunghezza massima percorso (0 = nessuna)", "int", 0,
                  minimum=0, maximum=32767, tooltip="Es. 250 per restare sotto MAX_PATH di Windows"),
        APPLY_TO,
    )

    def _clean(self, s: str) -> str:
        if self.remove_chars:
            s = s.translate({ord(c): None for c in self.remove_chars})
        if self.collapse_spaces:
            s = re.sub(r"\s{2,}", " ", s)
        extra = self.strip_chars or ""
        lead = (" \t" if self.strip in ("both", "left") else "") + extra
        trail = (" \t" if self.strip in ("both", "right") else "") + extra
        if lead:
            s = s.lstrip(lead)
        if trail:
            s = s.rstrip(trail)
        return s

    def apply(self, stem, ext, ctx):
        stem, ext = self.on_parts(stem, ext, self._clean)
        limit = int(self.max_length) or 10**9
        if self.max_path:
            budget = int(self.max_path) - len(os.path.join(ctx.item.dest_dir, ""))
            limit = min(limit, max(1, budget))
        full = join_name(stem, ext)
        if len(full) > limit:
            keep = limit - (len(ext) + 1 if ext else 0)
            stem = stem[:max(1, keep)].rstrip(" .")
        return stem, ext

    def describe(self) -> str:
        bits = []
        if self.strip != "none":
            bits.append(_("spazi"))
        if self.collapse_spaces:
            bits.append(_("spazi doppi"))
        if self.remove_chars:
            bits.append(f"“{self.remove_chars}”")
        if self.max_length:
            bits.append(_("max {n} car.").format(n=self.max_length))
        if self.max_path:
            bits.append(_("percorso ≤ {n}").format(n=self.max_path))
        return _("Pulisci: ") + (", ".join(bits) or "—") + self.target_label()
