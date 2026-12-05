"""Esecuzione di script utente per generare/trasformare i nomi.

* **Python** (nativo, nessuna dipendenza): il codice diventa il corpo di una
  funzione ``(name, ext, info, tag, state)``; un watchdog basato su
  ``sys.settrace`` interrompe gli script che superano il tempo massimo per file
  (cicli infiniti compresi).
* **JavaScript**: con il pacchetto ``quickjs`` (in-process, con limite di tempo)
  oppure tramite ``node`` nel PATH, avviato **una sola volta per batch** e
  interrogato riga per riga in JSON (veloce anche su 50.000 file), con timeout
  per file e riavvio automatico dopo un errore.

Attenzione: gli script hanno gli stessi permessi dell'utente; esegui solo
script di cui ti fidi.
"""
from __future__ import annotations

import builtins
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
import unicodedata
from datetime import datetime, timedelta
from typing import Any

from .i18n import _

SCRIPT_FILENAME = "<fileshift-script>"


class ScriptError(Exception):
    """Errore durante l'esecuzione dello script per un file."""


class ScriptTimeout(ScriptError):
    pass


class ScriptSetupError(Exception):
    """Lo script non può essere preparato (sintassi, motore mancante)."""


def normalize_result(result: Any, name: str, ext: str) -> tuple[str, str]:
    if result is None:
        return name, ext
    if isinstance(result, str):
        return result, ext
    if isinstance(result, dict):
        return str(result.get("name", name)), str(result.get("ext", ext))
    if isinstance(result, (tuple, list)) and len(result) == 2:
        return str(result[0]), str(result[1])
    raise ScriptError(_("valore restituito non valido: {value}").format(value=repr(result)))


# --------------------------------------------------------------------------- #
#  Python                                                                      #
# --------------------------------------------------------------------------- #
class PythonScript:
    def __init__(self, code: str, timeout_ms: int = 2000) -> None:
        self.timeout = max(1, int(timeout_ms)) / 1000
        body = textwrap.indent(textwrap.dedent(code or "pass"), "    ")
        source = ("def __fs_script__(name, ext, info, tag, state):\n"
                  f"{body}\n"
                  "    return name, ext\n")
        try:
            compiled = compile(source, SCRIPT_FILENAME, "exec")
        except SyntaxError as exc:
            line = (exc.lineno or 2) - 1
            raise ScriptSetupError(_("errore di sintassi alla riga {line}: {error}").format(
                line=line, error=exc.msg)) from exc
        env = {"__builtins__": builtins, "re": re, "datetime": datetime,
               "timedelta": timedelta, "math": math, "unicodedata": unicodedata,
               "os": os, "json": json}
        exec(compiled, env)  # noqa: S102 - è la funzione richiesta dall'utente
        self._fn = env["__fs_script__"]

    def call(self, name: str, ext: str, info: dict, tag, state: dict) -> tuple[str, str]:
        deadline = time.perf_counter() + self.timeout

        def local(frame, event, arg):
            if time.perf_counter() > deadline:
                raise ScriptTimeout(_("tempo massimo superato ({ms} ms)").format(
                    ms=f"{self.timeout * 1000:.0f}"))
            return local

        def tracer(frame, event, arg):
            return local if frame.f_code.co_filename == SCRIPT_FILENAME else None

        previous = sys.gettrace()
        sys.settrace(tracer)
        try:
            result = self._fn(name, ext, info, tag, state)
        except ScriptTimeout:
            raise
        except Exception as exc:  # errore dello script utente
            line = ""
            tb = exc.__traceback__
            while tb is not None:
                if tb.tb_frame.f_code.co_filename == SCRIPT_FILENAME:
                    line = _(" (riga {line})").format(line=tb.tb_lineno - 1)
                tb = tb.tb_next
            raise ScriptError(f"{type(exc).__name__}: {exc}{line}") from None
        finally:
            sys.settrace(previous)
        return normalize_result(result, name, ext)

    def close(self) -> None:
        pass


# --------------------------------------------------------------------------- #
#  JavaScript                                                                  #
# --------------------------------------------------------------------------- #
_NODE_BOOT = r"""
const rl = require('readline').createInterface({ input: process.stdin, terminal: false });
let fn = null; const state = {};
function out(o) { process.stdout.write(JSON.stringify(o) + '\n'); }
rl.on('line', (line) => {
  let msg;
  try { msg = JSON.parse(line); } catch (e) { out({ error: 'JSON: ' + e.message }); return; }
  if (msg.code !== undefined) {
    try {
      fn = new Function('name', 'ext', 'info', 'state', msg.code + '\n;return name;');
      out({ ok: true });
    }
    catch (e) { out({ error: 'Sintassi: ' + e.message }); }
    return;
  }
  try {
    const v = fn(msg.name, msg.ext, msg.info, state);
    if (v !== null && typeof v === 'object')
      out({ name: String(v.name ?? msg.name), ext: v.ext === undefined ? msg.ext : String(v.ext) });
    else out({ name: v === undefined || v === null ? msg.name : String(v), ext: msg.ext });
  } catch (e) { out({ error: (e && e.message) ? e.message : String(e) }); }
});
"""


def js_engine() -> str | None:
    try:
        import quickjs  # noqa: F401
        return "quickjs"
    except Exception:
        pass
    return "node" if shutil.which("node") else None


class _NodeProcess:
    def __init__(self, code: str, timeout: float) -> None:
        exe = shutil.which("node")
        if not exe:
            raise ScriptSetupError(_("Node.js non trovato nel PATH"))
        self.timeout = timeout
        self.proc = subprocess.Popen(
            [exe, "-e", _NODE_BOOT], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.lines: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        reply = self.request({"code": code}, max(timeout, 10.0))
        if "error" in reply:
            self.close()
            raise ScriptSetupError(reply["error"])

    def _reader(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.lines.put(line)
        self.lines.put("")

    def request(self, payload: dict, timeout: float | None = None) -> dict:
        assert self.proc.stdin is not None
        try:
            self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
            line = self.lines.get(timeout=timeout or self.timeout)
        except queue.Empty:
            self.close()
            raise ScriptTimeout(_("tempo massimo superato ({ms} ms)").format(
                ms=f"{self.timeout * 1000:.0f}")) from None
        except OSError as exc:
            self.close()
            raise ScriptError(_("processo node terminato: {error}").format(error=exc)) from None
        if not line:
            self.close()
            raise ScriptError(_("processo node terminato inaspettatamente"))
        return json.loads(line)

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass


class JavaScriptScript:
    def __init__(self, code: str, timeout_ms: int = 2000, engine: str | None = None) -> None:
        self.code = code or "return name;"
        self.timeout = max(1, int(timeout_ms)) / 1000
        self.engine = engine or js_engine()
        self._node: _NodeProcess | None = None
        if self.engine == "quickjs":
            import quickjs
            self._qjs = quickjs.Context()
            self._qjs.set_time_limit(max(1, math.ceil(self.timeout)))
            try:
                self._qjs.eval("var __fs_state = {};\n"
                               "function __fs_user(name, ext, info, state) {\n"
                               f"{self.code}\n;return name; }}\n"
                               "function __rf(name, ext, info) {\n"
                               "  const v = __fs_user(name, ext, JSON.parse(info), __fs_state);\n"
                               "  return JSON.stringify((v !== null && typeof v === 'object') ? v : "
                               "{name: (v === undefined || v === null) ? name : String(v)}); }")
            except Exception as exc:
                raise ScriptSetupError(_("Sintassi: {error}").format(error=exc)) from exc
            self._fn = self._qjs.get("__rf")
        elif self.engine == "node":
            self._node = _NodeProcess(self.code, self.timeout)
        else:
            raise ScriptSetupError(_("nessun motore JavaScript: installa Node.js (comando 'node' "
                                     "nel PATH) oppure 'pip install quickjs'"))

    def call(self, name: str, ext: str, info: dict, tag, state: dict) -> tuple[str, str]:
        if self.engine == "quickjs":
            try:
                data = json.loads(self._fn(name, ext, json.dumps(info, default=str)))
            except Exception as exc:
                msg = str(exc)
                if "interrupted" in msg.lower():
                    raise ScriptTimeout(_("tempo massimo superato")) from None
                raise ScriptError(msg) from None
            return normalize_result(data, name, ext)
        if self._node is None or not self._node.alive:
            self._node = _NodeProcess(self.code, self.timeout)      # riavvio dopo un timeout
        reply = self._node.request({"name": name, "ext": ext, "info": info})
        if "error" in reply:
            raise ScriptError(reply["error"])
        return normalize_result(reply, name, ext)

    def close(self) -> None:
        if self._node is not None:
            self._node.close()
            self._node = None


def make_runner(language: str, code: str, timeout_ms: int):
    if language == "javascript":
        return JavaScriptScript(code, timeout_ms)
    return PythonScript(code, timeout_ms)
