"""Base comune dei metodi di rinomina e catena (pipeline) serializzabile in JSON.

Ogni metodo è una sottoclasse di :class:`RenameMethod` in ``core/methods/``,
dichiara i propri campi in ``FIELDS`` (la GUI e la CLI li leggono per costruire
form e help) e trasforma la coppia (``stem``, ``ext``) di un elemento.
I metodi sono testabili singolarmente e combinabili in una :class:`RuleChain`.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from . import metadata
from .i18n import N_, _
from .matching import PatternError
from .models import FileItem, Timestamps, join_name, split_name

CHAIN_FORMAT = "fileshift-chain"
CHAIN_VERSION = 1


class RuleError(ValueError):
    """Configurazione di un metodo non valida (blocca l'intero batch)."""


class ItemError(Exception):
    """Errore limitato a un singolo elemento (es. eccezione in uno script)."""


# --------------------------------------------------------------------------- #
#  Descrizione dei campi (GUI e CLI)                                           #
# --------------------------------------------------------------------------- #
@dataclass(slots=True, frozen=True)
class FieldSpec:
    key: str
    label: str
    kind: str          # str | template | bool | int | choice | text | code | file | datetime
    default: Any = ""
    choices: tuple[tuple[str, str], ...] = ()
    minimum: int = -1_000_000
    maximum: int = 1_000_000
    tooltip: str = ""
    show_if: tuple[str, tuple[Any, ...]] | None = None   # visibile solo se campo == valore

    def visible(self, values: dict[str, Any]) -> bool:
        if self.show_if is None:
            return True
        key, allowed = self.show_if
        return values.get(key) in allowed


APPLY_TO = FieldSpec(
    "apply_to", N_("Applica a"), "choice", "name",
    (("name", N_("Nome")), ("ext", N_("Estensione")), ("full", N_("Nome + estensione"))),
    tooltip=N_("Parte del nome su cui agisce il metodo"),
)


# --------------------------------------------------------------------------- #
#  Contesto per singolo elemento                                               #
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class RuleContext:
    item: FileItem
    orig_stem: str
    orig_ext: str
    global_index: int = 0           # indice 0-based tra gli elementi abilitati
    folder_index: int = 0           # indice 0-based nella cartella
    folder_count: int = 0
    total: int = 0
    now: datetime = field(default_factory=datetime.now)
    current_stem: str = ""
    state: dict = field(default_factory=dict)      # condiviso nel batch (script)
    folder_items: list = field(default_factory=list)
    timestamps: Timestamps | None = None           # impostati dal metodo Timestamp

    def meta(self, group: str) -> dict:
        """Metadati del gruppo, letti al primo uso e messi in cache."""
        it = self.item
        if it.is_dir:
            return {}
        if it.meta is None:
            it.meta = {}
        value = it.meta.get(group)
        if value is None:
            value = it.meta[group] = metadata.get(group, it.path, it.size, it.mtime)
        return value


# --------------------------------------------------------------------------- #
#  Base dei metodi                                                             #
# --------------------------------------------------------------------------- #
METHODS: dict[str, type[RenameMethod]] = {}
ALIASES: dict[str, str] = {}


def register(cls: type[RenameMethod]) -> type[RenameMethod]:
    METHODS[cls.TYPE] = cls
    for alias in cls.ALIASES:
        ALIASES[alias] = cls.TYPE
    return cls


class RenameMethod:
    TYPE: ClassVar[str] = ""
    NUMBER: ClassVar[int] = 0            # posizione nell'elenco "Aggiungi metodo"
    LABEL: ClassVar[str] = ""
    SHORT: ClassVar[str] = ""            # etichetta breve per i pulsanti
    DESCRIPTION: ClassVar[str] = ""
    FIELDS: ClassVar[tuple[FieldSpec, ...]] = ()
    ALIASES: ClassVar[tuple[str, ...]] = ()
    MAX_ITEM_ERRORS: ClassVar[int] = 1_000_000

    def __init__(self, enabled: bool = True, **values: Any) -> None:
        self.enabled = enabled
        for spec in self.FIELDS:
            setattr(self, spec.key, values.get(spec.key, spec.default))
        self.item_errors = 0

    # --- serializzazione -------------------------------------------------- #
    def values(self) -> dict[str, Any]:
        return {spec.key: getattr(self, spec.key) for spec in self.FIELDS}

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.TYPE, "enabled": self.enabled, **self.values()}

    @classmethod
    def migrate(cls, data: dict[str, Any]) -> dict[str, Any]:
        """Adatta il JSON prima della lettura (punto di estensione per formati futuri)."""
        return data

    @staticmethod
    def from_dict(data: dict[str, Any]) -> RenameMethod:
        rtype = str(data.get("type", ""))
        rtype = ALIASES.get(rtype, rtype)
        cls = METHODS.get(rtype)
        if cls is None:
            raise RuleError(_("Tipo di metodo sconosciuto: {type}").format(type=repr(data.get("type"))))
        data = cls.migrate(dict(data))
        values: dict[str, Any] = {}
        for spec in cls.FIELDS:
            if spec.key not in data:
                continue
            v = data[spec.key]
            try:
                if spec.kind == "int":
                    v = int(v)
                elif spec.kind == "bool":
                    v = bool(v) if not isinstance(v, str) else v.lower() in ("1", "true", "yes", "si", "sì")
                elif spec.kind == "choice":
                    if v not in {c[0] for c in spec.choices}:
                        v = spec.default
                else:
                    v = "" if v is None else str(v)
            except (TypeError, ValueError) as exc:
                raise RuleError(_("{method}: valore non valido per {field}").format(
                    method=_(cls.LABEL), field=repr(spec.key))) from exc
            values[spec.key] = v
        return cls(enabled=bool(data.get("enabled", True)), **values)

    def copy(self) -> RenameMethod:
        return RenameMethod.from_dict(self.to_dict())

    def set(self, key: str, value: Any) -> None:
        setattr(self, key, value)

    # --- esecuzione ------------------------------------------------------- #
    def prepare(self, items: list[FileItem]) -> None:
        """Compila pattern/template; ``items`` = elementi abilitati del batch.

        Solleva ``RuleError`` se la configurazione non è valida.
        """
        self.item_errors = 0

    def finish(self) -> None:
        """Rilascia risorse (es. processi esterni) al termine del calcolo."""

    def warnings(self) -> list[str]:
        return []

    @property
    def meta_groups(self) -> set[str]:
        return set()

    def apply(self, stem: str, ext: str, ctx: RuleContext) -> tuple[str, str]:
        raise NotImplementedError

    def describe(self) -> str:
        return _(self.LABEL)

    # --- helper ----------------------------------------------------------- #
    def on_parts(self, stem: str, ext: str, func: Callable[[str], str]) -> tuple[str, str]:
        """Applica ``func`` alla parte scelta in "Applica a"."""
        target = getattr(self, "apply_to", "name")
        if target == "ext":
            return stem, func(ext)
        if target == "full":
            return split_name(func(join_name(stem, ext)))
        return func(stem), ext

    def target_label(self) -> str:
        return {"name": "", "ext": _(" [estensione]"), "full": _(" [nome+est.]")}.get(
            getattr(self, "apply_to", "name"), "")


# Nome breve usato dalla GUI
Rule = RenameMethod


# --------------------------------------------------------------------------- #
#  Catena di metodi                                                            #
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class ComputeResult:
    names: list[str]
    timestamps: list[Timestamps | None]
    errors: dict[int, str] = field(default_factory=dict)     # indice -> messaggio
    warnings: list[str] = field(default_factory=list)


class RuleChain:
    def __init__(self, rules: list[RenameMethod] | None = None, name: str = "") -> None:
        self.rules: list[RenameMethod] = list(rules or [])
        self.name = name

    def __len__(self) -> int:
        return len(self.rules)

    def __iter__(self):
        return iter(self.rules)

    @property
    def meta_groups(self) -> set[str]:
        out: set[str] = set()
        for r in self.rules:
            if r.enabled:
                out |= r.meta_groups
        return out

    @property
    def sets_timestamps(self) -> bool:
        return any(r.enabled and r.TYPE == "timestamp" for r in self.rules)

    # --- JSON ------------------------------------------------------------- #
    def to_dict(self) -> dict[str, Any]:
        return {"format": CHAIN_FORMAT, "version": CHAIN_VERSION, "name": self.name,
                "rules": [r.to_dict() for r in self.rules]}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | list) -> RuleChain:
        if isinstance(data, list):
            data = {"rules": data}
        if data.get("format", CHAIN_FORMAT) != CHAIN_FORMAT:
            raise RuleError(_("Il file non è una catena FileShift"))
        return cls([RenameMethod.from_dict(r) for r in data.get("rules", [])], data.get("name", ""))

    @classmethod
    def from_json(cls, text: str) -> RuleChain:
        try:
            return cls.from_dict(json.loads(text))
        except json.JSONDecodeError as exc:
            raise RuleError(_("JSON non valido: {error}").format(error=exc)) from exc

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.to_json())

    @classmethod
    def load(cls, path: str) -> RuleChain:
        with open(path, encoding="utf-8-sig") as fh:
            return cls.from_json(fh.read())

    def copy(self) -> RuleChain:
        return RuleChain([r.copy() for r in self.rules], self.name)

    # --- calcolo ---------------------------------------------------------- #
    def compute(self, items: list[FileItem], **kw) -> list[str] | None:
        """Solo i nuovi nomi (``None`` se annullato)."""
        res = self.compute_full(items, **kw)
        return None if res is None else res.names

    def compute_full(
        self,
        items: list[FileItem],
        cancel: Callable[[], bool] | None = None,
        progress: Callable[[int, int], None] | None = None,
        now: datetime | None = None,
    ) -> ComputeResult | None:
        """Calcola nuovi nomi e timestamp di ogni elemento (stesso ordine di ``items``).

        Gli elementi disabilitati mantengono il nome. Un ``ItemError`` lascia il
        nome invariato e viene riportato in ``errors``. ``RuleError`` blocca tutto.
        """
        active = [r for r in self.rules if r.enabled]
        enabled_items = [it for it in items if it.enabled]
        folders: dict[str, list[FileItem]] = {}
        for it in enabled_items:
            folders.setdefault(it.directory, []).append(it)

        prepared: list[RenameMethod] = []
        try:
            for idx, rule in enumerate(active, 1):
                try:
                    rule.prepare(enabled_items)
                except (RuleError, PatternError) as exc:
                    raise RuleError(_("Metodo {n} ({method}): {error}").format(
                        n=idx, method=_(rule.LABEL), error=exc)) from exc
                prepared.append(rule)
            return self._run(items, active, folders, len(enabled_items), cancel, progress, now)
        finally:
            for rule in prepared:
                try:
                    rule.finish()
                except Exception:
                    pass

    def _run(self, items, active, folders, total, cancel, progress, now) -> ComputeResult | None:
        now = now or datetime.now()
        names: list[str] = []
        stamps: list[Timestamps | None] = []
        errors: dict[int, str] = {}
        folder_seen: dict[str, int] = {}
        state: dict = {}
        heavy = any(r.meta_groups or r.TYPE == "script" for r in active)
        step = 500 if heavy else 5000
        gidx = 0
        n_items = len(items)
        for n, it in enumerate(items):
            if not it.enabled or not active:
                names.append(it.name)
                stamps.append(None)
                continue
            if n % step == 0 and n:
                if cancel is not None and cancel():
                    return None
                if progress is not None:
                    progress(n, n_items)
            stem, ext = split_name(it.name, it.is_dir)
            folder_list = folders[it.directory]
            fidx = folder_seen.get(it.directory, 0)
            folder_seen[it.directory] = fidx + 1
            ctx = RuleContext(it, stem, ext, gidx, fidx, len(folder_list), total, now, stem,
                              state, folder_list)
            gidx += 1
            try:
                for rule in active:
                    ctx.current_stem = stem
                    try:
                        stem, ext = rule.apply(stem, ext, ctx)
                    except ItemError as exc:
                        rule.item_errors += 1
                        if rule.item_errors > rule.MAX_ITEM_ERRORS:
                            raise RuleError(_("{method}: troppi errori, ultimo: {error}").format(
                                method=_(rule.LABEL), error=exc)) from exc
                        raise
                    except PatternError as exc:
                        raise RuleError(f"{_(rule.LABEL)}: {exc}") from exc
                if it.is_dir and ext:
                    stem, ext = join_name(stem, ext), ""
                names.append(join_name(stem, ext))
                stamps.append(ctx.timestamps)
            except ItemError as exc:
                errors[n] = str(exc)
                names.append(it.name)
                stamps.append(None)
        if progress is not None:
            progress(n_items, n_items)
        warnings: list[str] = []
        for r in active:
            warnings.extend(r.warnings())
        return ComputeResult(names, stamps, errors, warnings)


def make_rule(rule_type: str, **values: Any) -> RenameMethod:
    rule_type = ALIASES.get(rule_type, rule_type)
    cls = METHODS.get(rule_type)
    if cls is None:
        raise RuleError(_("Tipo di metodo sconosciuto: {type}").format(type=repr(rule_type)))
    unknown = [k for k in values if k != "enabled" and not any(f.key == k for f in cls.FIELDS)]
    if unknown:
        raise RuleError(_("{method}: campo sconosciuto {field} (validi: {valid})").format(
            method=cls.TYPE, field=repr(unknown[0]), valid=", ".join(f.key for f in cls.FIELDS)))
    return cls(**values)


def ensure_methods_loaded() -> None:
    from . import methods  # noqa: F401  (registra i 14 metodi)


ensure_methods_loaded()
