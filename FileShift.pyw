#!/usr/bin/env python3
r"""FileShift - unico entrypoint.

GUI:  python FileShift.pyw          (su Windows doppio clic: nessuna console)
CLI:  python FileShift.pyw run|preview|undo|history|methods|tags ...
      es. python FileShift.pyw preview D:\Foto --template "<Dir>_<Counter:001>"
"""
import os
import sys

_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if os.path.isdir(_SRC) and _SRC not in sys.path:
    sys.path.insert(0, _SRC)


def _fatal(message: str) -> None:
    """Mostra l'errore anche senza console (pythonw.exe)."""
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("FileShift", message)
        root.destroy()
    except Exception:
        sys.stderr.write(message + "\n")


if __name__ == "__main__":
    from fileshift.cli import COMMANDS

    if len(sys.argv) > 1 and (sys.argv[1] in COMMANDS or sys.argv[1] in ("-h", "--help", "--version")):
        from fileshift.cli import main as cli_main

        sys.exit(cli_main(sys.argv[1:]))
    try:
        import PySide6  # noqa: F401
    except ImportError:
        _fatal("PySide6 non è installato / PySide6 is not installed.\n\n"
               "pip install -r requirements.txt")
        sys.exit(1)
    from fileshift.app import main

    sys.exit(main())
