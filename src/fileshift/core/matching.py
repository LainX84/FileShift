"""Ricerca testuale unificata: testo letterale, wildcard (``*`` ``?``) o Regex."""
from __future__ import annotations

import re
from collections.abc import Callable

from .i18n import N_, _

MATCH_MODES: tuple[tuple[str, str], ...] = (
    ("literal", N_("Testo")),
    ("wildcard", N_("Wildcard (* ?)")),
    ("regex", N_("Regex")),
)
OCCURRENCES: tuple[tuple[str, str], ...] = (("all", N_("Tutte")), ("first", N_("Prima")),
                                                ("last", N_("Ultima")))


class PatternError(ValueError):
    pass


def wildcard_to_regex(pattern: str) -> str:
    """``*`` = qualsiasi sequenza, ``?`` = un carattere, il resto è letterale.

    Gli ``*`` interni sono "pigri" (``(*)`` si ferma alla prima parentesi
    chiusa), un ``*`` finale prende tutto fino alla fine.
    """
    out = []
    n = len(pattern)
    for i, ch in enumerate(pattern):
        if ch == "*":
            out.append(".*" if i == n - 1 else ".*?")
        elif ch == "?":
            out.append(".")
        else:
            out.append(re.escape(ch))
    return "".join(out)


def compile_pattern(pattern: str, mode: str = "literal", case_sensitive: bool = False) -> re.Pattern:
    flags = 0 if case_sensitive else re.IGNORECASE
    if mode == "regex":
        source = pattern
    elif mode == "wildcard":
        source = wildcard_to_regex(pattern)
    else:
        source = re.escape(pattern)
    try:
        return re.compile(source, flags)
    except re.error as exc:
        raise PatternError(_("Regex non valida: {error}").format(error=exc)) from exc


def convert_dollar_groups(repl: str) -> str:
    r"""Supporta ``$1`` / ``${nome}`` oltre a ``\1`` / ``\g<nome>``."""
    return re.sub(r"(?<!\\)\$(?:(\d+)|\{(\w+)\})",
                  lambda m: f"\\g<{m.group(1) or m.group(2)}>", repl)


def substitute(rx: re.Pattern, text: str, repl: Callable[[re.Match], str],
               occurrence: str = "all") -> str:
    try:
        if occurrence == "first":
            return rx.sub(repl, text, count=1)
        if occurrence == "last":
            matches = list(rx.finditer(text))
            if not matches:
                return text
            m = matches[-1]
            return text[:m.start()] + repl(m) + text[m.end():]
        return rx.sub(repl, text)
    except (re.error, IndexError) as exc:
        raise PatternError(_("Sostituzione non valida: {error}").format(error=exc)) from exc


def make_replacer(replacement: str, mode: str) -> Callable[[re.Match], str]:
    """Funzione di sostituzione: espande i gruppi solo in modalità Regex."""
    if mode == "regex":
        template = convert_dollar_groups(replacement)
        return lambda m: m.expand(template)
    return lambda _m: replacement


def find(rx: re.Pattern, text: str, occurrence: str = "first") -> re.Match | None:
    if occurrence == "last":
        last = None
        for last in rx.finditer(text):  # noqa: B007
            pass
        return last
    return rx.search(text)
