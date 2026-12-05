#!/usr/bin/env bash
# Aggiunge FileShift al menu applicazioni dell'utente corrente (nessun sudo).
# Per la versione portable o una build locale (il pacchetto .deb lo fa da sé).
# Uso: install-desktop-entry.sh [percorso dell'eseguibile o della cartella FileShift]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TARGET="${1:-$ROOT/dist/FileShift}"
[ -d "$TARGET" ] && TARGET="$TARGET/FileShift"
[ -x "$TARGET" ] || { echo "Eseguibile non trovato: compila prima con build_linux.sh"; exit 1; }
mkdir -p ~/.local/share/applications ~/.local/share/icons/hicolor/256x256/apps
python3 - "$ROOT/assets/icon.png" ~/.local/share/icons/hicolor/256x256/apps/fileshift.png <<'PY'
import sys
from PIL import Image
Image.open(sys.argv[1]).resize((256, 256)).save(sys.argv[2])
PY
sed "s|^Exec=.*|Exec=\"$TARGET\" %F|" "$ROOT/build/linux/fileshift.desktop" \
    > ~/.local/share/applications/fileshift.desktop
update-desktop-database ~/.local/share/applications 2>/dev/null || true
echo "Installato: ~/.local/share/applications/fileshift.desktop"
