#!/usr/bin/env bash
# Compila FileShift per macOS (.app). Uso: ./build/build_macos.sh [opzioni di build.py]
# Esempi: ./build/build_macos.sh --installer --portable
#         ./build/build_macos.sh --portable
# Nota: l'app non è firmata. Al primo avvio: clic destro > Apri, oppure
#   xattr -dr com.apple.quarantine dist/FileShift.app
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv-build ] || python3 -m venv .venv-build
# shellcheck disable=SC1091
source .venv-build/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements-dev.txt
if [[ " $* " == *" nuitka "* ]]; then python -m pip install "nuitka>=2.4" ordered-set zstandard; fi
python build/build.py "$@"
echo "Fatto. Risultato in dist/"
