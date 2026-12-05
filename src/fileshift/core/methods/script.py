"""14. Script — nomi generati da codice Python (nativo) o JavaScript."""
from __future__ import annotations

from datetime import datetime

from ..i18n import _
from ..rules import FieldSpec, ItemError, RenameMethod, RuleError, register
from ..scripting import ScriptError, ScriptSetupError, js_engine, make_runner
from ..tags import Template

PY_EXAMPLE = '''# Variabili: name (senza estensione), ext, info (dict), state (dict del batch)
# Funzioni:  tag("<Dir>") per usare qualsiasi tag.  Moduli: re, datetime, math, unicodedata
# Restituisci il nuovo nome (str), (nome, ext) oppure modifica name/ext.
name = re.sub(r"[_.]+", " ", name).strip()
if info["index"] == 0:
    state["visti"] = 0
state["visti"] += 1
return f"{state['visti']:03d} - {name}"
'''

JS_EXAMPLE = '''// Variabili: name, ext, info (oggetto), state (oggetto del batch)
// Restituisci il nuovo nome (string) oppure {name, ext}.
return name.replace(/[_.]+/g, " ").trim();
'''

HELP_INFO_KEYS = ("original, stem, ext, folder, dir, path, relpath, index, folder_index, total, "
                  "folder_count, size, modified, created, is_dir")


@register
class ScriptMethod(RenameMethod):
    TYPE = "script"
    NUMBER = 14
    LABEL = "Script"
    SHORT = "Script"
    DESCRIPTION = "Esegue uno script Python (nativo) o JavaScript (Node.js o quickjs) per ogni " \
                  f"elemento. info contiene: {HELP_INFO_KEYS}."
    FIELDS = (
        FieldSpec("language", "Linguaggio", "choice", "python",
                  (("python", "Python"), ("javascript", "JavaScript"))),
        FieldSpec("code", "Codice", "code", PY_EXAMPLE),
        FieldSpec("timeout_ms", "Tempo massimo per file (ms)", "int", 2000, minimum=10,
                  maximum=600_000),
        FieldSpec("max_errors", "Interrompi dopo N errori", "int", 25, minimum=1, maximum=1_000_000),
    )

    def prepare(self, items) -> None:
        super().prepare(items)
        self.MAX_ITEM_ERRORS = int(self.max_errors)
        self._tags: dict[str, Template] = {}
        try:
            self._runner = make_runner(self.language, self.code, int(self.timeout_ms))
        except ScriptSetupError as exc:
            raise RuleError(str(exc)) from exc

    def finish(self) -> None:
        runner = getattr(self, "_runner", None)
        if runner is not None:
            runner.close()
            self._runner = None

    @staticmethod
    def info(ctx) -> dict:
        import os
        it = ctx.item
        return {
            "original": it.name, "stem": ctx.orig_stem, "ext": ctx.orig_ext,
            "folder": os.path.basename(it.directory), "dir": it.directory, "path": it.path,
            "relpath": os.path.relpath(it.directory, it.root) if it.root else "",
            "index": ctx.global_index, "folder_index": ctx.folder_index, "total": ctx.total,
            "folder_count": ctx.folder_count, "size": it.size,
            "modified": datetime.fromtimestamp(it.mtime).isoformat(timespec="seconds"),
            "created": datetime.fromtimestamp(it.ctime or it.mtime).isoformat(timespec="seconds"),
            "is_dir": it.is_dir,
        }

    def apply(self, stem, ext, ctx):
        def tag(expr: str) -> str:
            tpl = self._tags.get(expr)
            if tpl is None:
                tpl = self._tags[expr] = Template(expr)
            return tpl.render(ctx)

        try:
            new_stem, new_ext = self._runner.call(stem, ext, self.info(ctx), tag, ctx.state)
        except ScriptError as exc:
            raise ItemError(f"Script: {exc}") from None
        return new_stem, new_ext.lstrip(".")

    def describe(self) -> str:
        lines = [ln for ln in self.code.splitlines()
                 if ln.strip() and not ln.lstrip().startswith(("#", "//"))]
        first = lines[0].strip() if lines else ""
        engine = "" if self.language == "python" else \
            f" via {js_engine() or _('motore mancante')}"
        return f"Script {self.language}{engine}: {first[:40]}"
