#!/usr/bin/env bash
# Compila FileShift per Linux. Uso: ./build/build_linux.sh [opzioni di build.py]
# Esempi: ./build/build_linux.sh --installer --portable --onefile
#         ./build/build_linux.sh --tool nuitka --onefile
# Dipendenze di sistema (Debian/Ubuntu) per Qt:
#   sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv-build ] || python3 -m venv .venv-build
# shellcheck disable=SC1091
source .venv-build/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements-dev.txt
if [[ " $* " == *" nuitka "* ]]; then python -m pip install "nuitka>=2.4" ordered-set zstandard; fi
python build/build.py "$@"
# Installazione opzionale nel menu applicazioni dell'utente:
#   ./build/linux/install-desktop-entry.sh
echo "Fatto. Risultato in dist/"
