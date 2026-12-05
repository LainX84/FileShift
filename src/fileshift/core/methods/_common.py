"""Campi condivisi dai metodi basati su ricerca (testo / wildcard / regex)."""
from __future__ import annotations

from ..matching import MATCH_MODES, OCCURRENCES
from ..rules import FieldSpec

MATCH_MODE = FieldSpec("match_mode", "Tipo di ricerca", "choice", "literal", MATCH_MODES,
                       tooltip="Testo letterale, wildcard (* = qualsiasi, ? = un carattere) "
                               "o espressione regolare")
CASE_SENSITIVE = FieldSpec("case_sensitive", "Maiuscole/minuscole esatte", "bool", False)
OCCURRENCE = FieldSpec("occurrence", "Occorrenze", "choice", "all", OCCURRENCES)
MATCH_FIELDS = (MATCH_MODE, CASE_SENSITIVE, OCCURRENCE)

