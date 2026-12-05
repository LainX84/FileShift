"""``python -m fileshift`` (con ``src`` nel PYTHONPATH o dopo ``pip install .``) e
entrypoint dell'eseguibile console ``FileShift-cli``.

Senza argomenti avvia la GUI, con un comando avvia la CLI.
"""
import sys

from fileshift.cli import COMMANDS
from fileshift.cli import main as cli_main


def main() -> int:
    if len(sys.argv) > 1 and (sys.argv[1] in COMMANDS or sys.argv[1].startswith("-")):
        return cli_main(sys.argv[1:])
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return cli_main(sys.argv[1:] or ["--help"])    # FileShift-cli: solo riga di comando
    from fileshift.app import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
