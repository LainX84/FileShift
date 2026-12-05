"""8. New names based on a list — assegna i nomi da un elenco (testo o file)."""
from __future__ import annotations

from ..i18n import _
from ..models import split_name
from ..rules import FieldSpec, ItemError, RenameMethod, RuleError, register


@register
class ListNamesMethod(RenameMethod):
    TYPE = "list_names"
    NUMBER = 8
    LABEL = "Nomi da elenco"
    SHORT = "Nomi da elenco"
    DESCRIPTION = "Assegna i nuovi nomi in ordine da un elenco (una riga per elemento). " \
                  "Segnala se l'elenco ha più o meno righe dei file."
    FIELDS = (
        FieldSpec("names", "Elenco nomi", "text", "",
                  tooltip="Un nome per riga, nello stesso ordine della lista dei file"),
        FieldSpec("file", "Oppure da file", "file", "",
                  tooltip="File di testo UTF-8 (una riga per nome); ha la precedenza sull'elenco"),
        FieldSpec("apply_to", "Il nome nell'elenco è", "choice", "name",
                  (("name", "Solo nome (mantieni estensione)"), ("full", "Nome + estensione"))),
        FieldSpec("skip_empty", "Ignora righe vuote", "bool", True),
        FieldSpec("scope", "Abbinamento", "choice", "global",
                  (("global", "Ordine globale"), ("folder", "Riparte in ogni cartella"))),
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        text = self.names
        if self.file:
            try:
                with open(self.file, encoding="utf-8-sig") as fh:
                    text = fh.read()
            except OSError as exc:
                raise RuleError(_("Impossibile leggere {path}: {error}").format(
                    path=self.file, error=exc.strerror or exc)) from exc
        lines = [ln.rstrip("\r") for ln in text.split("\n")]
        if self.skip_empty:
            lines = [ln for ln in lines if ln.strip()]
        self._names = [ln.strip() for ln in lines]
        self._warn: list[str] = []
        if self.scope == "global":
            n_items = len(items)
            if self._names and len(self._names) != n_items:
                self._warn.append(
                    _("Nomi da elenco: {names} nomi per {items} elementi").format(
                        names=len(self._names), items=n_items) + " "
                    + (_("(gli elementi in eccesso restano invariati)") if len(self._names) < n_items
                       else _("(i nomi in eccesso vengono ignorati)")))

    def warnings(self) -> list[str]:
        return list(getattr(self, "_warn", []))

    def apply(self, stem, ext, ctx):
        idx = ctx.folder_index if self.scope == "folder" else ctx.global_index
        if not self._names:
            return stem, ext
        if idx >= len(self._names):
            raise ItemError(_("Nessun nome in elenco per l'elemento n. {n}").format(n=idx + 1))
        value = self._names[idx]
        if self.apply_to == "full":
            return split_name(value, ctx.item.is_dir)
        return value, ext

    def describe(self) -> str:
        n = len([ln for ln in self.names.splitlines() if ln.strip()])
        src = _("file {path}").format(path=self.file) if self.file else \
            _("{n} nomi").format(n=n)
        return _("Nomi da elenco ({source})").format(source=src)
