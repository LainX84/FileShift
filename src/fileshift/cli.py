"""Riga di comando di FileShift: batch, preset e modalità senza aprire la GUI.

Esempi::

    fileshift preview D:/Foto --preset examples/presets/foto-data-scatto.json
    fileshift run D:/Foto --template "<Dir> - <DirCounter:001>" --yes
    fileshift run ./musica --rule "replace:find=_;replace= " --rule "case:mode=title"
    fileshift run ./scan --mode copy --dest ./out --keep-structure --yes
    fileshift run ./foto --mode timestamps --rule "timestamp:source=exif" --yes
    fileshift undo --last --yes
    fileshift history
    fileshift methods replace
    fileshift tags

Avvio: ``python FileShift.pyw <comando>``, ``python -m fileshift <comando>``
oppure l'eseguibile ``FileShift-cli``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

from . import __app_name__, __version__
from .core import i18n, rollback, scanner
from .core.i18n import _, languages, normalize_code, set_language, thousands
from .core.models import (
    BATCH_MODE_LABELS,
    BATCH_MODES,
    PROBLEM_STATUSES,
    ExecutionResult,
    ScanOptions,
    Status,
)
from .core.renamer import analyze, apply_results, build_operations, execute
from .core.rules import METHODS, RenameMethod, RuleChain, RuleError, make_rule
from .core.tags import TAGS_HELP

COMMANDS = ("run", "preview", "undo", "history", "methods", "tags", "languages")
EXIT_OK, EXIT_ERRORS, EXIT_USAGE, EXIT_ABORTED = 0, 1, 2, 3


# --------------------------------------------------------------------------- #
#  Output                                                                      #
# --------------------------------------------------------------------------- #
def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


class Out:
    def __init__(self, quiet: bool = False, color: bool | None = None) -> None:
        self.quiet = quiet
        tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
        self.color = tty and os.environ.get("NO_COLOR") is None if color is None else color
        if self.color and sys.platform.startswith("win"):
            os.system("")                                   # abilita le sequenze ANSI

    def c(self, text: str, code: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.color else text

    def print(self, *args, **kw) -> None:
        if not self.quiet:
            print(*args, **kw)

    def err(self, text: str) -> None:
        print(self.c(text, "31"), file=sys.stderr)


STATUS_COLORS = {Status.OK: "32", Status.UNCHANGED: "90", Status.COLLISION: "33",
                 Status.INVALID: "31", Status.ERROR: "31", Status.DONE: "36", Status.FAILED: "31"}


# --------------------------------------------------------------------------- #
#  Costruzione della catena                                                    #
# --------------------------------------------------------------------------- #
def _coerce(cls: type[RenameMethod], key: str, raw: str):
    spec = next((f for f in cls.FIELDS if f.key == key), None)
    if spec is None:
        valid = ", ".join(f.key for f in cls.FIELDS)
        raise RuleError(_("{method}: campo sconosciuto {field} (validi: {valid})").format(
            method=cls.TYPE, field=repr(key), valid=valid))
    if spec.kind == "int":
        return int(raw)
    if spec.kind == "bool":
        return raw.strip().lower() in ("1", "true", "yes", "si", "sì", "on")
    if spec.kind == "choice" and raw not in {c[0] for c in spec.choices}:
        valid = ", ".join(c[0] for c in spec.choices)
        raise RuleError(_("{method}.{field}: valore {value} non valido (ammessi: {valid})").format(
            method=cls.TYPE, field=key, value=repr(raw), valid=valid))
    return raw.replace("\\n", "\n")


def parse_rule(spec: str) -> RenameMethod:
    r"""``tipo:chiave=valore;chiave=valore`` (``\;`` per un punto e virgola) o JSON."""
    spec = spec.strip()
    if spec.startswith("{"):
        try:
            return RenameMethod.from_dict(json.loads(spec))
        except json.JSONDecodeError as exc:
            raise RuleError(_("--rule JSON non valido: {error}").format(error=exc)) from exc
    rtype, _sep, rest = spec.partition(":")
    rule = make_rule(rtype.strip())
    cls = type(rule)
    for part in re.split(r"(?<!\\);", rest) if rest else []:
        if not part.strip():
            continue
        key, eq, value = part.partition("=")
        if not eq:
            raise RuleError(_("--rule {method}: atteso chiave=valore, trovato {part}").format(
                method=rtype, part=repr(part)))
        rule.set(key.strip(), _coerce(cls, key.strip(), value.replace("\\;", ";")))
    return rule


def build_chain(args) -> RuleChain:
    chain = RuleChain()
    for path in args.preset or []:
        chain.rules.extend(RuleChain.load(path).rules)
    if args.template:
        chain.rules.append(make_rule("newname", template=args.template))
    for spec in args.rule or []:
        chain.rules.append(parse_rule(spec))
    return chain


# --------------------------------------------------------------------------- #
#  Comandi                                                                     #
# --------------------------------------------------------------------------- #
def _progress(out: Out, label: str):
    tty = sys.stderr.isatty() and not out.quiet
    last = [0.0]

    def report(done: int, total: int) -> None:
        if not tty:
            return
        now = time.monotonic()
        if done < total and now - last[0] < 0.1:
            return
        last[0] = now
        pct = done * 100 // total if total else 100
        sys.stderr.write(f"\r{label}: {thousands(done)}/{thousands(total)} ({pct}%)   ")
        if done >= total:
            sys.stderr.write("\n")
        sys.stderr.flush()
    return report


def cmd_run(args, out: Out, dry_run: bool) -> int:
    if args.json:
        out.quiet = True                  # su stdout solo il documento JSON finale
    try:
        chain = build_chain(args)
    except (RuleError, OSError) as exc:
        out.err(_("Errore nella catena: {error}").format(error=exc))
        return EXIT_USAGE
    if args.mode == "timestamps" and not chain.sets_timestamps:
        out.err(_("La modalità 'timestamps' richiede un metodo 'timestamp' "
                  "(es. --rule \"timestamp:source=exif\")."))
        return EXIT_USAGE
    if args.mode in ("copy", "move") and not args.dest:
        out.err(_("La modalità '{mode}' richiede --dest CARTELLA.").format(mode=args.mode))
        return EXIT_USAGE
    if not chain.rules and args.mode in ("rename",):
        out.err(_("Nessun metodo: usa --preset, --template o --rule."))
        return EXIT_USAGE
    for p in args.paths:
        if not os.path.exists(p):
            out.err(_("Percorso inesistente: {path}").format(path=p))
            return EXIT_USAGE

    exts = tuple(e.strip().lstrip(".") for e in (args.ext or "").replace(";", ",").split(",")
                 if e.strip())
    opts = ScanOptions(recursive=not args.no_recursive, extensions=exts,
                       include_pattern=args.include or "", exclude_pattern=args.exclude or "",
                       include_hidden=args.hidden, item_types=args.items)
    t0 = time.perf_counter()
    res = scanner.scan(args.paths, opts)
    scanner.sort_items(res.items)
    items = res.items
    out.print(f"{__app_name__} {__version__} — {_(BATCH_MODE_LABELS[args.mode])} — "
              + _("{n} elementi trovati").format(n=thousands(len(items))))
    if not items:
        return EXIT_OK
    try:
        computed = chain.compute_full(items, progress=_progress(out, _("Anteprima")))
    except RuleError as exc:
        out.err(str(exc))
        return EXIT_USAGE
    assert computed is not None
    for w in computed.warnings:
        out.print(out.c(_("Avviso: {text}").format(text=w), "33"))
    stats = analyze(items, computed.names, res.dir_entries, args.collisions, mode=args.mode,
                    dest_dir=args.dest or "", keep_structure=args.keep_structure,
                    timestamps=computed.timestamps, item_errors=computed.errors)
    t1 = time.perf_counter()

    report: dict | None = None
    if args.json:
        rows = [{"path": it.path, "new_name": it.new_name, "dest": it.new_path,
                 "status": it.status.name.lower(), "message": it.message,
                 "timestamps": it.ts_new} for it in items]
        report = {"mode": args.mode, "dry_run": dry_run, "warnings": computed.warnings, "stats": {
            "total": stats.total, "ok": stats.to_rename, "unchanged": stats.unchanged,
            "collisions": stats.collisions, "invalid": stats.invalid, "errors": stats.errors},
            "items": rows}
    else:
        _print_preview(items, args, out)
        out.print("\n" + _("Pronti: {ok} · invariati: {same} · collisioni: {coll} · "
                           "non validi: {inv} · errori: {err}").format(
            ok=thousands(stats.to_rename), same=thousands(stats.unchanged), coll=stats.collisions,
            inv=stats.invalid, err=stats.errors) + f"   ({t1 - t0:.2f}s)")

    def emit(result=None) -> None:
        if report is not None:
            if result is not None:
                report["result"] = {"done": result.done, "total": result.total,
                                    "cancelled": result.cancelled, "log": result.log_path,
                                    "errors": [{"path": p, "error": e} for p, e in result.errors],
                                    "warnings": result.warnings}
            print(json.dumps(report, ensure_ascii=False, indent=1))

    if dry_run:
        emit()
        return EXIT_OK if not stats.problems else EXIT_ERRORS
    ops = build_operations(items, args.mode)
    if not ops:
        out.print(_("Niente da fare."))
        emit()
        return EXIT_OK
    if not args.yes:
        if not sys.stdin.isatty():
            out.err(_("Conferma richiesta: aggiungi --yes per eseguire senza domande."))
            return EXIT_ABORTED
        answer = input(_("Eseguire {n} operazioni? [s/N] ").format(n=thousands(len(ops))))
        if answer.strip().lower() not in YES:
            out.print(_("Annullato."))
            emit()
            return EXIT_ABORTED
    log = rollback.RollbackLog("rename", mode=args.mode)
    result = None
    try:
        result = execute(ops, log, progress=_progress(out, _("Esecuzione")))
    except KeyboardInterrupt:
        out.err(_("Interrotto: le operazioni eseguite sono nel log (usa 'undo --last')."))
    finally:
        log.finish(result or ExecutionResult(total=len(ops), done=len(log.entries)))
    if result is None:
        return EXIT_ERRORS
    apply_results(items, result, res.dir_entries)
    for w in result.warnings:
        out.print(out.c(_("Avviso: {text}").format(text=w), "33"))
    for path, msg in result.errors[:50]:
        out.err(f"  {path}: {msg}")
    out.print(_("Completate {done}/{total} operazioni.").format(
        done=thousands(result.done), total=thousands(result.total))
              + (f" Log: {result.log_path}" if result.log_path else ""))
    emit(result)
    return EXIT_ERRORS if result.errors else EXIT_OK


def _print_preview(items, args, out: Out) -> None:
    shown = 0
    limit = args.limit
    for it in items:
        if it.status == Status.UNCHANGED and not args.all:
            continue
        if limit and shown >= limit and it.status not in PROBLEM_STATUSES:
            continue
        shown += 1
        target = it.new_name if it.dest_dir == it.directory else os.path.join(it.dest_dir, it.new_name)
        status = out.c(f"[{it.status.label}]", STATUS_COLORS.get(it.status, "0"))
        msg = f" {it.message}" if it.message else ""
        kind = "/" if it.is_dir else ""
        out.print(f"{status} {it.path}{kind}\n    → {target}{kind}{out.c(msg, '90')}")
    hidden = sum(1 for it in items if it.status == Status.OK) - min(
        shown, sum(1 for it in items if it.status == Status.OK))
    if limit and hidden > 0:
        out.print(out.c(_("… altri {n} elementi (usa --limit 0 per vederli tutti)").format(
            n=thousands(hidden)), "90"))


def cmd_undo(args, out: Out) -> int:
    log = rollback.last_undoable() if args.last or not args.log else rollback.find_log(args.log)
    if log is None:
        out.err(_("Nessun batch da annullare.") if not args.log
                else _("Log non trovato: {id}").format(id=args.log))
        return EXIT_USAGE
    if log.undone:
        out.err(_("Il batch {id} è già stato annullato.").format(id=log.id))
        return EXIT_USAGE
    out.print(_("Batch {id} ({mode}, {n} elementi, {date})").format(
        id=log.id, mode=log.mode, n=log.count, date=log.created[:19]))
    if log.copies:
        out.print(out.c(_("Attenzione: verranno eliminate {n} copie create dal batch.").format(
            n=log.copies), "33"))
    if not args.yes:
        if not sys.stdin.isatty():
            out.err(_("Conferma richiesta: aggiungi --yes."))
            return EXIT_ABORTED
        if input(_("Ripristinare? [s/N] ")).strip().lower() not in YES:
            return EXIT_ABORTED
    result = rollback.undo(log, progress=_progress(out, _("Ripristino")))
    for path, msg in result.errors[:50]:
        out.err(f"  {path}: {msg}")
    out.print(_("Ripristinate {done}/{total} operazioni.").format(done=result.done,
                                                                 total=result.total))
    return EXIT_ERRORS if result.errors else EXIT_OK


def cmd_history(args, out: Out) -> int:
    logs = rollback.list_logs()[: args.limit or None]
    if args.json:
        print(json.dumps([{k: getattr(log, k) for k in ("id", "kind", "mode", "created", "status",
                                                        "count", "undone", "path")}
                          for log in logs], ensure_ascii=False, indent=1))
        return EXIT_OK
    if not logs:
        out.print(_("Nessun batch nella cronologia."))
    for log in logs:
        flag = out.c(_(" [annullato]"), "90") if log.undone else ""
        out.print(f"{log.id}  {log.created.replace('T', ' ')[:19]}  {log.kind:<6} {log.mode:<10} "
                  f"{log.count:>7}  {log.status}{flag}")
    out.print("\n" + _("Cartella dei log: {path}").format(path=rollback.logs_dir()))
    return EXIT_OK


def cmd_methods(args, out: Out) -> int:
    methods = sorted(METHODS.values(), key=lambda c: c.NUMBER)
    if args.type:
        methods = [c for c in methods if c.TYPE == args.type]
        if not methods:
            out.err(_("Metodo sconosciuto: {type}").format(type=args.type))
            return EXIT_USAGE
    for cls in methods:
        out.print(out.c(f"{cls.NUMBER:>2}. {cls.TYPE}", "1") + f" — {_(cls.LABEL)}")
        out.print(f"    {_(cls.DESCRIPTION)}")
        if args.type or args.verbose:
            for f in cls.FIELDS:
                choices = f" [{'|'.join(c[0] for c in f.choices)}]" if f.choices else ""
                default = repr(f.default) if f.kind != "code" else _("(esempio)")
                out.print(f"      {f.key:<16} {f.kind:<9} default={default}{choices}  {_(f.label)}")
    if not args.type:
        out.print("\n" + _("Dettagli dei campi: fileshift methods <tipo>   "
                           "Uso: --rule \"tipo:campo=valore;campo=valore\""))
    return EXIT_OK


def cmd_tags(args, out: Out) -> int:
    cat = None
    for category, tag, desc in TAGS_HELP:
        if category != cat:
            cat = category
            out.print(out.c(f"\n{_(category)}", "1"))
        out.print(f"  {tag:<42} {_(desc)}")
    return EXIT_OK


def cmd_languages(args, out: Out) -> int:
    if args.new:
        try:
            path = i18n.create_template(args.new, args.output, overwrite=args.force)
        except (i18n.CatalogError, OSError) as exc:
            out.err(str(exc))
            return EXIT_USAGE
        out.print(_("Creato: {path}").format(path=path))
        out.print(_("Traduci i valori di \"strings\", poi riavvia FileShift e scegli la lingua."))
        return EXIT_OK
    if args.check:
        try:
            rep = i18n.check_catalog(args.check)
        except i18n.CatalogError as exc:
            out.err(str(exc))
            return EXIT_ERRORS
        cat = rep.catalog
        out.print(out.c(f"{cat.code} — {cat.name}", "1") + f"  ({rep.coverage:.0%})")
        for title, items in ((_("Testi mancanti (verrà usato l'inglese)"), rep.missing),
                             (_("Testi non più usati"), rep.obsolete),
                             (_("Uguali all'inglese (da verificare)"), rep.untranslated),
                             (_("Scartati"), cat.problems)):
            if items:
                out.print(f"\n{title}: {len(items)}")
                for text in items[:50]:
                    out.print(f"  {text}" if items is cat.problems else f"  {text!r}")
                if len(items) > 50:
                    out.print("  " + _("… e altri {n}").format(n=len(items) - 50))
        return EXIT_ERRORS if cat.problems else EXIT_OK
    current = i18n.get_language()
    for code, name in languages().items():
        if code == "auto":
            continue
        cat = i18n.discover()[code]
        mark = "*" if code == current else " "
        where = ", ".join(str(p) for p in cat.paths) or _("incluso")
        out.print(f"{mark} {code:<7} {name:<20} {i18n.coverage(code):>5.0%}  {where}")
    for err in i18n.discovery_errors():
        out.err(err)
    out.print("\n" + _("Cartelle delle traduzioni:"))
    for folder in i18n.lang_dirs():
        out.print(f"  {folder}")
    out.print(_("Nuova lingua: fileshift languages --new fr"))
    return EXIT_OK


# --------------------------------------------------------------------------- #
#  Parser                                                                      #
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fileshift", description=f"{__app_name__} {__version__} — "
        + _("rinomina massiva da riga di comando"), formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_("Codici di uscita: 0 ok, 1 errori/problemi, 2 uso errato, 3 annullato."))
    p.add_argument("--version", action="version", version=f"{__app_name__} {__version__}")
    p.add_argument("--quiet", "-q", action="store_true", help=_("output minimo"))
    p.add_argument("--no-color", action="store_true", help=_("disattiva i colori"))
    langs = tuple(languages())
    p.add_argument("--lang", type=normalize_code, choices=langs, default=argparse.SUPPRESS,
                   help=_("lingua dei messaggi ({codes})").format(codes=", ".join(langs)))
    # le opzioni globali valgono anche dopo il comando (fileshift run ... --quiet)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--quiet", "-q", action="store_true", default=argparse.SUPPRESS,
                        help=_("output minimo"))
    common.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS,
                        help=_("disattiva i colori"))
    common.add_argument("--lang", type=normalize_code, choices=langs, default=argparse.SUPPRESS,
                        help=_("lingua dei messaggi ({codes})").format(codes=", ".join(langs)))
    sub = p.add_subparsers(dest="command", required=True, metavar=_("COMANDO"))
    _add = sub.add_parser
    sub.add_parser = lambda *a, **k: _add(*a, parents=[common], **k)  # type: ignore[method-assign]

    def batch_parser(name: str, help_text: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_text, description=help_text)
        sp.add_argument("paths", nargs="+", metavar=_("PERCORSO"), help=_("file e/o cartelle"))
        g = sp.add_argument_group(_("metodi"))
        g.add_argument("--preset", "-p", action="append", metavar="FILE.json",
                       help=_("catena JSON (ripetibile: le catene vengono concatenate)"))
        g.add_argument("--template", "-t", metavar=_("MODELLO"),
                       help=_('scorciatoia per un metodo "newname", es. "<Dir>_<Counter:001>"'))
        g.add_argument("--rule", "-r", action="append", metavar="SPEC",
                       help=_('metodo aggiuntivo: "tipo:campo=valore;campo=valore" o JSON'))
        g = sp.add_argument_group(_("modalità"))
        g.add_argument("--mode", "-m", choices=BATCH_MODES, default="rename")
        g.add_argument("--dest", "-d", metavar=_("CARTELLA"), help=_("destinazione per copy/move"))
        g.add_argument("--keep-structure", action="store_true",
                       help=_("mantiene le sottocartelle relative nella destinazione"))
        g.add_argument("--collisions", choices=("skip", "suffix"), default="skip",
                       help=_("skip = segnala e salta, suffix = aggiunge (2), (3)…"))
        g = sp.add_argument_group(_("selezione"))
        g.add_argument("--items", choices=("files", "folders", "both"), default="files")
        g.add_argument("--ext", metavar="jpg,png", help=_("solo queste estensioni"))
        g.add_argument("--include", metavar="GLOB", help=_('pattern da includere, es. "IMG_*;*.webp"'))
        g.add_argument("--exclude", metavar="GLOB", help=_("pattern da escludere"))
        g.add_argument("--no-recursive", action="store_true", help=_("non entrare nelle sottocartelle"))
        g.add_argument("--hidden", action="store_true", help=_("includi file nascosti"))
        g = sp.add_argument_group("output")
        g.add_argument("--json", action="store_true", help=_("anteprima/risultato in JSON"))
        g.add_argument("--limit", type=int, default=50, help=_("righe di anteprima (0 = tutte)"))
        g.add_argument("--all", action="store_true", help=_("mostra anche gli invariati"))
        return sp

    run = batch_parser("run", _("esegue il batch (chiede conferma se manca --yes)"))
    run.add_argument("--yes", "-y", action="store_true", help=_("non chiedere conferma"))
    run.add_argument("--dry-run", "-n", action="store_true", help=_("come 'preview'"))
    batch_parser("preview", _("mostra l'anteprima senza modificare nulla"))

    u = sub.add_parser("undo", help=_("annulla un batch (default: l'ultimo)"))
    u.add_argument("log", nargs="?", help=_("id o percorso del log (vedi 'history')"))
    u.add_argument("--last", action="store_true", help=_("ultimo batch non annullato"))
    u.add_argument("--yes", "-y", action="store_true")

    h = sub.add_parser("history", help=_("elenca i batch eseguiti"))
    h.add_argument("--limit", type=int, default=20)
    h.add_argument("--json", action="store_true")

    m = sub.add_parser("methods", help=_("elenca i 14 metodi e i loro campi"))
    m.add_argument("type", nargs="?", help=_("mostra i campi di un metodo"))
    m.add_argument("--verbose", "-v", action="store_true", help=_("campi di tutti i metodi"))

    sub.add_parser("tags", help=_("elenca i tag disponibili"))

    lg = sub.add_parser("languages", help=_("lingue disponibili e strumenti per i traduttori"))
    g = lg.add_mutually_exclusive_group()
    g.add_argument("--new", metavar=_("CODICE"),
                   help=_("crea FileShift-i18n-<codice>.json partendo dall'inglese (es. fr, de, pt_BR)"))
    g.add_argument("--check", metavar="FILE.json", help=_("controlla un file di traduzione"))
    lg.add_argument("--output", "-o", metavar=_("CARTELLA"),
                    help=_("cartella per --new (default: la cartella delle traduzioni dell'utente)"))
    lg.add_argument("--force", action="store_true", help=_("sovrascrive un file esistente"))
    return p


YES = ("s", "si", "sì", "y", "yes")


def _lang_from_argv(argv: list[str]) -> str | None:
    for i, arg in enumerate(argv):
        if arg == "--lang" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--lang="):
            return arg.split("=", 1)[1]
    return os.environ.get("FILESHIFT_LANG")


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    set_language(_lang_from_argv(argv) or "auto")
    args = build_parser().parse_args(argv)
    out = Out(quiet=args.quiet, color=False if args.no_color else None)
    try:
        if args.command in ("run", "preview"):
            return cmd_run(args, out, dry_run=args.command == "preview" or
                           getattr(args, "dry_run", False))
        return {"undo": cmd_undo, "history": cmd_history, "methods": cmd_methods,
                "tags": cmd_tags, "languages": cmd_languages}[args.command](args, out)
    except KeyboardInterrupt:
        out.err(_("Interrotto."))
        return EXIT_ABORTED


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
